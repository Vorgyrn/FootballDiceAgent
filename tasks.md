# footballdice.py
1. change the resolve_off_pre_play_actions works
   - instead of resolving the audible then choosing the roll, the audible and number of dice to be rolled should be chosen at once
2. Figure out if the agent can decide to do onside kicks or not
   
# FBDAgent.py
1. Agent
   - change build_tree method to build from different perspectives (ie start with off or def)
   - change build_tree method to build to vairable depth
2. split the choose_best_action method into two
   1. choose best off action
   2. choose best def action
