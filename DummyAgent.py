class DummyAgent:
    score=0
    def __init__(self, name="Dummy", role=1):
        self.name = name
        # 0 for p1, 1 for p2
        self.role = role

    def call_play(self, state):
        if self.role == state.offense:
            if state.offense_plays == ["Return", "Don't return"]:
                return 0
            if "Kick" in state.offense_plays[0]:
                if "Onside Kick" in state.offense_plays:
                    return state.offense_plays.index("Onside Kick")
                else:
                    return state.offense_plays.index('Long Kick (2 dice)')

            # always punt if able
            elif "PUNT" in state.offense_plays:
                return state.offense_plays.index("PUNT")

            # use special rolll if available
            elif "ROLL_1" in state.offense_plays:
                return state.offense_plays.index("ROLL_1") 
            # default to roll 2
            else:
                return state.offense_plays.index("ROLL_2") 

        else:
            # defense always do nothing
            return 0

    def call_time_out(self, state):
        # always use TO if asked
        return "yes"
    
    def call_audible(self, state):
        # determine actions for the given game state
        raise NotImplementedError
    def call_blitz(self, state, table):
        # determine actions for the given game state
        raise NotImplementedError
    
    def __repr__(self):
        return f"{self.name}"
