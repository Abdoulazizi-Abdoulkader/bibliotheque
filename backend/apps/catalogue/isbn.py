"""Contrôle des ISBN (10 et 13 chiffres)."""


def normaliser_isbn(brut: str) -> str:
    return (brut or "").replace("-", "").replace(" ", "").strip().upper()


def isbn_valide(isbn: str) -> bool:
    if len(isbn) == 10:
        if not (isbn[:9].isdigit() and (isbn[9].isdigit() or isbn[9] == "X")):
            return False
        chiffres = [int(c) for c in isbn[:9]] + [10 if isbn[9] == "X" else int(isbn[9])]
        return sum((10 - i) * c for i, c in enumerate(chiffres)) % 11 == 0
    if len(isbn) == 13:
        if not isbn.isdigit() or isbn[:3] not in ("978", "979"):
            return False
        somme = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(isbn))
        return somme % 10 == 0
    return False
