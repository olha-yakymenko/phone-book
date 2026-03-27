class Contact:
    def __init__(self, id=None, name=None, phone=None):
        self.id = id
        self.name = name
        self.phone = phone

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'phone': self.phone
        }