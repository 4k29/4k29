"""Run the frozen trainer with its inherited evaluator routed to this study."""
import sys
import train_weights
from evaluate import write_evaluation

if __name__=='__main__':
    train_weights.old_evaluate=write_evaluation
    arm=sys.argv[1]
    if arm=='preflight':train_weights.preflight()
    else:train_weights.training(arm)
