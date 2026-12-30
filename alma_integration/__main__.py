"""Compatibility entry for the original local Alma terminal."""
import argparse
from xiaonuan_adapters.__main__ import main as launch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root')
    args = parser.parse_args()
    launch(['chat', args.root, 'alma'])


if __name__ == '__main__':
    main()
