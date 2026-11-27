"""Entry point: python3 -m minios"""

from minios.shell import MiniShell


def main():
    print("MiniOS shell. Type help for the command list, exit to quit.")
    shell = MiniShell()
    shell.run_interactive()


if __name__ == "__main__":
    main()
