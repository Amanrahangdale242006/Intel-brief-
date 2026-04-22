def clean_text(text):
    return text.strip().replace("\n", " ")


def truncate(text, length=200):
    return text[:length] + "..." if len(text) > length else text