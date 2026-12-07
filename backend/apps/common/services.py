"""Outils communs aux services métier."""


class ServiceError(Exception):
    """Violation d'une règle métier détectée dans un service.

    `message` est destiné à l'utilisateur final ; `code` permet un traitement
    programmatique côté appelant (web, API).
    """

    def __init__(self, message: str, *, code: str = "invalid"):
        super().__init__(message)
        self.message = message
        self.code = code
