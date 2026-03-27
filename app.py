import os
import re
import json
import time
import sqlite3
import logging
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
from database import Database
from models import Contact

# Konfiguracja logowania
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('app_debug.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

load_dotenv()

app = Flask(__name__)
db = Database()

GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
if not GEMINI_API_KEY:
    logger.warning("GEMINI_API_KEY not found in environment variables")
    client = None
else:
    logger.info(f"Using API key: {GEMINI_API_KEY[:15]}...")  
    try:
        from google import genai
        client = genai.Client(api_key=GEMINI_API_KEY)
        logger.info("✓ Gemini client initialized")
    except ImportError:
        logger.warning("google-genai package not installed")
        client = None
    except Exception as e:
        logger.warning(f"Failed to initialize Gemini client: {e}")
        client = None

def with_retry(func, max_retries=3, delay=0.1):
    """Retry function if database is locked"""
    for attempt in range(max_retries):
        try:
            return func()
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e) and attempt < max_retries - 1:
                logger.warning(f"Database locked, retry {attempt + 1}/{max_retries}")
                time.sleep(delay * (attempt + 1))
                continue
            raise
    return None

def is_valid_command(command):
    """Check if command is meaningful"""
    command_lower = command.lower().strip()
    
    meaningless_commands = ['phone', 'number', 'contact', 'add', 'delete', 'search', 'edit', 'show', 'list', '?', 'help', '']
    
    if command_lower in meaningless_commands:
        return False, "Please provide a complete command. Example: 'Add John with number 123456789'"
    
    if len(command.split()) < 2:
        return False, "Command too short. Please use format like: 'Add John with number 123456789'"
    
    return True, None

def normalize_name(name):
    """Normalize name for comparison"""
    if not name:
        return ""
    return re.sub(r'[?.,!;:]$', '', name).strip().lower()

def parse_command_with_llm(command):
    """Parse natural language command using Gemini"""
    logger.info(f"🤖 Parsing with LLM: '{command}'")
    
    if not client:
        logger.warning("No Gemini client available")
        return None, "AI service not configured"
    
    prompt = f"""
    Parse the following phone book command and return a JSON object with:
    - action: one of ["add", "edit", "delete", "search", "list"]
    - name: the contact name (if present)
    - phone: the phone number (if present)
    
    IMPORTANT RULES:
    - ALWAYS use lowercase for action
    - For commands asking to show/display/list/view all contacts, use action "list"
    - For commands asking to add/create/insert a contact, use action "add"
    - For commands asking to delete/remove a contact, use action "delete"
    - For commands asking to find/lookup/search for a contact, use action "search"
    - For commands asking to change/update/edit a contact, use action "edit"
    
    Examples:
    "Add John with number 123456789" -> {{"action": "add", "name": "John", "phone": "123456789"}}
    "Delete John" -> {{"action": "delete", "name": "John", "phone": null}}
    "What is the phone number for John?" -> {{"action": "search", "name": "John", "phone": null}}
    "Show all contacts" -> {{"action": "list", "name": null, "phone": null}}
    "Change John's number to 555666777" -> {{"action": "edit", "name": "John", "phone": "555666777"}}

    Command to parse: "{command}"

    Return ONLY the JSON object, no other text.
    """
    
    try:
        response = client.models.generate_content(
            model='gemini-2.0-flash',
            contents=prompt
        )
        
        json_str = response.text.strip()
        json_str = re.sub(r'^```json\s*', '', json_str)
        json_str = re.sub(r'\s*```$', '', json_str)
        
        parsed = json.loads(json_str)
        logger.info(f"✅ LLM parsed: {parsed}")
        return parsed, None
    except Exception as e:
        error_msg = str(e).lower()
        logger.error(f"❌ LLM error: {e}")
        if 'quota' in error_msg or 'exceeded' in error_msg or '429' in error_msg or 'rate' in error_msg:
            return None, "QUOTA_EXCEEDED"
        elif 'resource' in error_msg and 'exhausted' in error_msg:
            return None, "QUOTA_EXCEEDED"
        else:
            return None, f"AI error: {str(e)}"

def parse_command_fallback(command):
    """Fallback parser when AI is unavailable"""
    logger.info(f"📝 Parsing with fallback parser: '{command}'")
    command_original = command
    command_lower = command.lower().strip()
    
    # List all contacts
    if any(word in command_lower for word in ['show all', 'list all', 'display all', 'view all', 'all contacts']):
        logger.info("✅ Fallback: detected LIST action")
        return {'action': 'list', 'name': None, 'phone': None}
    
    # EDIT patterns - MUST come BEFORE search patterns
    edit_patterns = [
        (r'(?:change|edit|update)\s+([a-zA-Z\s]+?)(?:\'s)?\s+number\s+to\s+(\d[\d\s\-]+)', 'edit pattern 1'),
        (r'(?:change|edit|update)\s+number\s+for\s+([a-zA-Z\s]+?)\s+to\s+(\d[\d\s\-]+)', 'edit pattern 2'),
        (r'(?:change|edit|update)\s+([a-zA-Z\s]+?)\s+to\s+(\d[\d\s\-]+)', 'edit pattern 3'),
        (r'(?:change|edit|update)\s+([a-zA-Z\s]+?)(?:\'s)?\s+phone\s+to\s+(\d[\d\s\-]+)', 'edit pattern 4'),
    ]
    
    for pattern, pattern_name in edit_patterns:
        match = re.search(pattern, command_original, re.IGNORECASE)
        if match:
            name = match.group(1).strip()
            name = re.sub(r'[?.,!;:]$', '', name)
            phone = match.group(2).strip()
            phone = re.sub(r'\s+', '', phone)
            logger.info(f"✅ Fallback: detected EDIT action using {pattern_name} - name='{name}', phone='{phone}'")
            return {'action': 'edit', 'name': name, 'phone': phone}
    
    # ADD patterns
    add_patterns = [
        r'add\s+([a-zA-Z\s]+?)\s+(?:with\s+)?(?:number\s+)?(\d[\d\s\-]+)',
        r'create\s+([a-zA-Z\s]+?)\s+(?:with\s+)?(?:number\s+)?(\d[\d\s\-]+)',
        r'new\s+contact\s+([a-zA-Z\s]+?)\s+(?:with\s+)?(?:number\s+)?(\d[\d\s\-]+)'
    ]
    for pattern in add_patterns:
        match = re.search(pattern, command_original, re.IGNORECASE)
        if match:
            logger.info(f"✅ Fallback: detected ADD action - name='{match.group(1).strip()}', phone='{match.group(2).strip()}'")
            return {'action': 'add', 'name': match.group(1).strip(), 'phone': match.group(2).strip()}
    
    # DELETE patterns
    delete_patterns = [
        r'delete\s+([a-zA-Z\s]+?)(?:\?|\s|$)',
        r'remove\s+([a-zA-Z\s]+?)(?:\?|\s|$)'
    ]
    for pattern in delete_patterns:
        match = re.search(pattern, command_original, re.IGNORECASE)
        if match:
            name = match.group(1).strip()
            name = re.sub(r'[?.,!;:]$', '', name)
            if name.lower() not in ['phone', 'number', 'contact', '']:
                logger.info(f"✅ Fallback: detected DELETE action - name='{name}'")
                return {'action': 'delete', 'name': name, 'phone': None}
    
    # SEARCH patterns - now after edit patterns
    search_patterns = [
        (r'(?:what is|find|search|get|lookup|show me)\s+(?:the\s+)?(?:phone\s+)?(?:number\s+)?(?:for\s+)?([a-zA-Z\s]+?)(?:\?|\s|$)', 'search pattern 1'),
        (r'(?:phone|number)\s+(?:for|of)\s+([a-zA-Z\s]+?)(?:\?|\s|$)', 'search pattern 2'),
        (r'([a-zA-Z\s]+?)(?:\'s)?\s+(?:phone|number)(?:\?|\s|$)', 'search pattern 3'),
        (r'what\s+(?:is|are)\s+([a-zA-Z\s]+?)(?:\'s)?\s+(?:phone|number)', 'search pattern 4'),
    ]
    
    for pattern, pattern_name in search_patterns:
        match = re.search(pattern, command_original, re.IGNORECASE)
        if match:
            name = match.group(1).strip()
            name = re.sub(r'[?.,!;:]$', '', name)
            name = re.sub(r'\s+$', '', name)
            if name.lower() not in ['phone', 'number', 'contact', 'the', 'for', '']:
                logger.info(f"✅ Fallback: detected SEARCH action using {pattern_name} - name='{name}'")
                return {'action': 'search', 'name': name, 'phone': None}
    
    logger.warning(f"❌ Fallback: no pattern matched for command: '{command}'")
    return None

def find_contact_by_name(contacts, search_name):
    """Find contact by name with fuzzy matching"""
    if not search_name:
        return None
    
    search_normalized = normalize_name(search_name)
    logger.debug(f"Searching for '{search_name}' (normalized: '{search_normalized}')")
    
    for contact in contacts:
        contact_normalized = normalize_name(contact.name)
        logger.debug(f"Checking contact: '{contact.name}' (normalized: '{contact_normalized}')")
        
        if contact_normalized == search_normalized:
            logger.info(f"✅ Found exact match: {contact.name}")
            return contact
        
        if search_normalized in contact_normalized or contact_normalized in search_normalized:
            logger.info(f"✅ Found fuzzy match: {contact.name}")
            return contact
    
    logger.warning(f"❌ No contact found for '{search_name}'")
    return None

@app.route('/')
def index():
    contacts = with_retry(lambda: db.get_all_contacts())
    return render_template('index.html', contacts=contacts or [])

@app.route('/api/command', methods=['POST'])
def process_command():
    data = request.json
    command = data.get('command', '').strip()
    
    logger.info(f"=" * 50)
    logger.info(f"📨 Received command: '{command}'")
    
    if not command:
        logger.warning("Empty command received")
        return jsonify({'success': False, 'message': 'Please enter a command'}), 200
    
    valid, error_msg = is_valid_command(command)
    if not valid:
        logger.warning(f"Invalid command: {error_msg}")
        return jsonify({'success': False, 'message': error_msg}), 200
    
    parsed = None
    error = None
    used_fallback = False
    
    if client:
        logger.info("Attempting to parse with LLM...")
        parsed, error = parse_command_with_llm(command)
        if error == "QUOTA_EXCEEDED":
            logger.warning("LLM quota exceeded, using fallback parser")
            parsed = parse_command_fallback(command)
            used_fallback = True
            if not parsed:
                logger.error("Fallback parser also failed")
                return jsonify({
                    'success': False, 
                    'message': 'Command not recognized. Try: "Add John with number 123456789", "Delete John", or "Show all contacts"'
                }), 200
        elif error:
            logger.error(f"LLM error: {error}")
            return jsonify({'success': False, 'message': 'Unable to process command. Please try again.'}), 200
        else:
            logger.info(f"LLM parsed successfully: {parsed}")
    else:
        logger.info("No LLM client, using fallback parser")
        parsed = parse_command_fallback(command)
        used_fallback = True
        if not parsed:
            logger.error("Fallback parser failed")
            return jsonify({
                'success': False, 
                'message': 'Command not recognized. Try: "Add John with number 123456789", "Delete John", or "Show all contacts"'
            }), 200
    
    if not parsed:
        logger.error("No parsed result")
        return jsonify({
            'success': False, 
            'message': 'Command not recognized. Try: "Add John with number 123456789", "Delete John", or "Show all contacts"'
        }), 200
    
    action = parsed.get('action', '').lower()
    logger.info(f"🎯 Detected action: '{action}'")
    
    action_map = {
        'show': 'list', 'display': 'list', 'all': 'list', 'view': 'list', 'getall': 'list',
        'add': 'add', 'create': 'add', 'insert': 'add', 'new': 'add',
        'delete': 'delete', 'remove': 'delete', 'del': 'delete', 'erase': 'delete',
        'edit': 'edit', 'update': 'edit', 'change': 'edit', 'modify': 'edit',
        'search': 'search', 'find': 'search', 'get': 'search', 'lookup': 'search'
    }
    
    if action in action_map:
        action = action_map[action]
        logger.info(f"📌 Mapped action to: '{action}'")
    
    name = parsed.get('name')
    phone = parsed.get('phone')
    
    if name:
        name = name.strip()
        name = re.sub(r'[?.,!;:]$', '', name)
        logger.info(f"📛 Processed name: '{name}'")
    if phone:
        phone = phone.strip()
        phone = re.sub(r'\s+', '', phone)
        logger.info(f"📞 Processed phone: '{phone}'")
    
    try:
        if action == 'add':
            logger.info(f"➕ Executing ADD for name='{name}', phone='{phone}'")
            if not name or not phone:
                return jsonify({'success': False, 'message': 'Missing name or phone number. Example: "Add John with number 123456789"'}), 200
            
            def add_operation():
                return db.add_contact(name, phone)
            
            success, message = with_retry(add_operation)
            logger.info(f"ADD result: success={success}, message={message}")
            return jsonify({'success': success, 'message': message, 'fallback_mode': used_fallback})
        
        elif action == 'search':
            logger.info(f"🔍 Executing SEARCH for name='{name}'")
            if not name:
                return jsonify({'success': False, 'message': 'Please specify a name to search for. Example: "Search John"'}), 200
            
            def get_contacts():
                return db.get_all_contacts()
            
            contacts = with_retry(get_contacts) or []
            contact = find_contact_by_name(contacts, name)
            
            if contact:
                logger.info(f"✅ Found contact: {contact.name} - {contact.phone}")
                return jsonify({
                    'success': True, 
                    'message': f"📞 {contact.name}: {contact.phone}", 
                    'contact': contact.to_dict(),
                    'fallback_mode': used_fallback
                })
            else:
                available_names = ', '.join([c.name for c in contacts[:5]]) if contacts else 'none'
                logger.warning(f"❌ Contact not found: '{name}'. Available: {available_names}")
                return jsonify({'success': False, 'message': f'No contact found for "{name}". Available contacts: {available_names}'}), 200
        
        elif action == 'delete':
            logger.info(f"🗑️ Executing DELETE for name='{name}'")
            if not name:
                return jsonify({'success': False, 'message': 'Please specify a name to delete. Example: "Delete John"'}), 200
            
            def get_contacts_for_delete():
                return db.get_all_contacts()
            
            contacts = with_retry(get_contacts_for_delete) or []
            contact = find_contact_by_name(contacts, name)
            
            if contact:
                logger.info(f"Found contact to delete: ID={contact.id}, name={contact.name}")
                def delete_operation():
                    return db.delete_contact(contact.id)
                
                success, message = with_retry(delete_operation)
                logger.info(f"DELETE result: success={success}, message={message}")
                return jsonify({'success': success, 'message': message, 'fallback_mode': used_fallback})
            else:
                available_names = ', '.join([c.name for c in contacts[:5]]) if contacts else 'none'
                logger.warning(f"❌ Contact not found for deletion: '{name}'. Available: {available_names}")
                return jsonify({'success': False, 'message': f'No contact found for "{name}". Available contacts: {available_names}'}), 200
        
        elif action == 'edit':
            logger.info(f"✏️ Executing EDIT for name='{name}', phone='{phone}'")
            if not name or not phone:
                return jsonify({'success': False, 'message': 'Missing name or phone number. Example: "Change John\'s number to 987654321"'}), 200
            
            def get_contacts_for_edit():
                return db.get_all_contacts()
            
            contacts = with_retry(get_contacts_for_edit) or []
            contact = find_contact_by_name(contacts, name)
            
            if contact:
                logger.info(f"Found contact to edit: ID={contact.id}, name={contact.name}, current phone={contact.phone}")
                logger.info(f"Updating phone from '{contact.phone}' to '{phone}'")
                
                def edit_operation():
                    return db.edit_contact(contact.id, contact.name, phone)
                
                success, message = with_retry(edit_operation)
                logger.info(f"EDIT result: success={success}, message={message}")
                
                if success:
                    # Verify the update
                    def verify_operation():
                        return db.get_contact_by_id(contact.id)
                    
                    updated_contact = with_retry(verify_operation)
                    logger.info(f"Verification: updated contact phone = {updated_contact.phone if updated_contact else 'None'}")
                    
                    return jsonify({
                        'success': True, 
                        'message': f'✅ Successfully changed {contact.name}\'s number from {contact.phone} to {phone}',
                        'contacts': [c.to_dict() for c in with_retry(lambda: db.get_all_contacts())],
                        'fallback_mode': used_fallback
                    })
                else:
                    return jsonify({'success': False, 'message': message, 'fallback_mode': used_fallback})
            else:
                available_names = ', '.join([c.name for c in contacts[:5]]) if contacts else 'none'
                logger.warning(f"❌ Contact not found for edit: '{name}'. Available: {available_names}")
                return jsonify({'success': False, 'message': f'No contact found for "{name}". Available contacts: {available_names}'}), 200
        
        elif action == 'list':
            logger.info("📋 Executing LIST all contacts")
            def list_operation():
                return db.get_all_contacts()
            
            contacts = with_retry(list_operation) or []
            contacts_list = [c.to_dict() for c in contacts]
            logger.info(f"Found {len(contacts_list)} contacts")
            
            if len(contacts_list) == 0:
                return jsonify({
                    'success': True, 
                    'contacts': contacts_list,
                    'count': 0,
                    'message': 'No contacts found. Add your first contact!',
                    'fallback_mode': used_fallback
                })
            return jsonify({
                'success': True, 
                'contacts': contacts_list,
                'count': len(contacts_list),
                'message': f"Found {len(contacts_list)} contact{'' if len(contacts_list) == 1 else 's'}",
                'fallback_mode': used_fallback
            })
        
        else:
            logger.warning(f"Unknown action: '{action}'")
            return jsonify({'success': False, 'message': f"Unknown action. Try: add, search, delete, edit, or list"}), 200
            
    except sqlite3.OperationalError as e:
        logger.error(f"Database locked error: {e}")
        return jsonify({
            'success': False, 
            'message': 'Database is busy. Please try again in a moment.'
        }), 200
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return jsonify({
            'success': False, 
            'message': 'Unable to access contacts. Please try again.'
        }), 200

@app.route('/api/contacts', methods=['GET'])
def get_contacts():
    try:
        def get_all():
            return db.get_all_contacts()
        
        contacts = with_retry(get_all) or []
        return jsonify({'contacts': [c.to_dict() for c in contacts]})
    except Exception as e:
        logger.error(f"Error fetching contacts: {e}")
        return jsonify({'contacts': [], 'error': 'Unable to load contacts'}), 200

@app.route('/api/contacts', methods=['POST'])
def add_contact():
    data = request.json
    name = data.get('name')
    phone = data.get('phone')
    
    if not name or not phone:
        return jsonify({'success': False, 'message': 'Name and phone are required'}), 400
    
    try:
        def add_op():
            return db.add_contact(name, phone)
        
        success, message = with_retry(add_op)
        return jsonify({'success': success, 'message': message})
    except sqlite3.OperationalError as e:
        return jsonify({'success': False, 'message': 'Database is busy. Please try again.'}), 200
    except Exception as e:
        logger.error(f"Error adding contact: {e}")
        return jsonify({'success': False, 'message': 'Unable to add contact'}), 200

@app.route('/api/contacts/<int:contact_id>', methods=['PUT'])
def update_contact(contact_id):
    data = request.json
    try:
        def update_op():
            return db.edit_contact(contact_id, data.get('name'), data.get('phone'))
        
        success, message = with_retry(update_op)
        return jsonify({'success': success, 'message': message})
    except sqlite3.OperationalError as e:
        return jsonify({'success': False, 'message': 'Database is busy. Please try again.'}), 200
    except Exception as e:
        logger.error(f"Error updating contact: {e}")
        return jsonify({'success': False, 'message': 'Unable to update contact'}), 200

@app.route('/api/contacts/<int:contact_id>', methods=['DELETE'])
def delete_contact(contact_id):
    try:
        def delete_op():
            return db.delete_contact(contact_id)
        
        success, message = with_retry(delete_op)
        return jsonify({'success': success, 'message': message})
    except sqlite3.OperationalError as e:
        return jsonify({'success': False, 'message': 'Database is busy. Please try again.'}), 200
    except Exception as e:
        logger.error(f"Error deleting contact: {e}")
        return jsonify({'success': False, 'message': 'Unable to delete contact'}), 200

if __name__ == '__main__':
    app.run(debug=True, port=5000)