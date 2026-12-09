"""Run research commands with PR144's shared tokenizer for both condition labels."""
import runpy
import sys

from study import ROOT, runner

def main():
    tokenizer=runner.tokenizer
    runner.tokenizer=lambda _arm:tokenizer('A')
    script,*args=sys.argv[1:]
    path=(ROOT/script).resolve()
    if path.parent!=ROOT or path.suffix!='.py':
        raise ValueError('Expected a Python command inside the research directory')
    sys.argv=[str(path),*args]
    runpy.run_path(str(path),run_name='__main__')

if __name__=='__main__':
    main()
