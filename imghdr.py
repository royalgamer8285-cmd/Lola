"""Compatibility shim for Python 3.13 which removed imghdr."""
def what(file, h=None):
    return None
def tests():
    return {}
