"""Adapt the same deterministic Desk used by M0."""



class Turns:
    def __init__(self, desk, agent=None):
        self.desk = desk
        self.agent = agent

    def initial_language(self, result, language):
        if result["version"] == 0:
            return {
                **result,
                "language": language,
                "reply": self.desk.reply_text("OPTIONS", language, None),
            }
        return result

    def create(self, language):
        return self.initial_language(self.desk.create(), language)

    def state(self, call_id, language):
        return self.initial_language(self.desk.state(call_id), language)

    def send(self, call_id, turn):
        if self.agent:
            return self.agent.turn(call_id, turn.event_id, turn.version, turn.text)
        return self.desk.send(call_id, turn.event_id, turn.version, turn.text)
