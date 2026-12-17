class RetryLater(Exception):
    def __init__(self, when, reason="Cooldown; trailing analysis remains pending"):
        super().__init__(reason)
        self.when = when
