
class Player:
    score=0
    def __init__(self, name="Human", role=None):
        self.name = name
        # 0 for p1, 1 for p2
        self.role = role

    def call_play(self, state):
        # determine actions for the given game state
        raise NotImplementedError

    def call_time_out(self, state):
        # determine actions for the given game state
        raise NotImplementedError
    def call_audible(self, state):
        # determine actions for the given game state
        raise NotImplementedError
    def call_blitz(self, state, table):
        # determine actions for the given game state
        raise NotImplementedError
    def __repr__(self):
        return f"{self.name}"
