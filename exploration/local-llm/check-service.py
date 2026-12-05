"""Check the active local model using the English-first client."""
import sys
from chat import main

if __name__ == '__main__':
    if '--check' not in sys.argv:
        sys.argv.append('--check')
    main()
