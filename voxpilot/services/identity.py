"""A fictional account boundary. Never trust names spoken by callers."""


class PersistentSessions:
    def __init__(self, repo, desk, turns):
        self.repo, self.desk, self.turns = repo, desk, turns

    def verify(self, token):
        return self.repo.identity(token, "customer")

    def open_call(self, token, language, _create):
        customer = self.verify(token)
        pref = self.repo.preference(customer)
        language = pref["language"] if pref else language
        result = self.turns.initial_language(self.desk.create_owned(customer), language)
        return token, result

    def ownership(self, token, call_id):
        customer = self.verify(token)
        self.repo.owner(customer, call_id)
        pref = self.repo.preference(customer)
        return pref["language"] if pref else "en"
