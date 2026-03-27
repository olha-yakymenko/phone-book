import sqlite3
from models import Contact

class Database:
    def __init__(self, db_path='phonebook.db'):
        self.db_path = db_path
        self.init_db()

    def init_db(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                phone TEXT NOT NULL
            )
        ''')
        conn.commit()
        conn.close()

    def add_contact(self, name, phone):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('INSERT INTO contacts (name, phone) VALUES (?, ?)', 
                         (name.strip(), phone.strip()))
            conn.commit()
            conn.close()
            return True, "Contact added successfully"
        except sqlite3.IntegrityError:
            return False, "A contact with this name already exists"
        except Exception as e:
            return False, f"Error: {str(e)}"

    def edit_contact(self, contact_id, name, phone):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('UPDATE contacts SET name=?, phone=? WHERE id=?', 
                         (name.strip(), phone.strip(), contact_id))
            conn.commit()
            affected = cursor.rowcount
            conn.close()
            if affected > 0:
                return True, "Contact updated successfully"
            return False, "Contact not found"
        except Exception as e:
            return False, f"Error: {str(e)}"

    def delete_contact(self, contact_id):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM contacts WHERE id=?', (contact_id,))
            conn.commit()
            affected = cursor.rowcount
            conn.close()
            if affected > 0:
                return True, "Contact deleted successfully"
            return False, "Contact not found"
        except Exception as e:
            return False, f"Error: {str(e)}"

    def get_contact_by_name(self, name):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name, phone FROM contacts WHERE name=?', 
                     (name.strip(),))
        row = cursor.fetchone()
        conn.close()
        if row:
            return Contact(id=row[0], name=row[1], phone=row[2])
        return None

    def get_all_contacts(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name, phone FROM contacts ORDER BY name')
        rows = cursor.fetchall()
        conn.close()
        return [Contact(id=row[0], name=row[1], phone=row[2]) for row in rows]

    def get_contact_by_id(self, contact_id):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT id, name, phone FROM contacts WHERE id=?', 
                     (contact_id,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return Contact(id=row[0], name=row[1], phone=row[2])
        return None