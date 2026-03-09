# Global status updates shown in the Streamlit UI sidebar spinner
_updates: list[str] = []

def add_status(message: str) -> None:
    _updates.append(message)

def clear_status() -> None:
    _updates.clear()

def get_status() -> list[str]:
    return _updates.copy()
