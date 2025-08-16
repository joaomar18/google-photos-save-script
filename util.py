def escape_q(s: str) -> str:
    # Escape single quotes for Drive 'q' queries
    return s.replace("'", "\\'")