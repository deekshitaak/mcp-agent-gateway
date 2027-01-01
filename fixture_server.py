"""Launch one of the fixture tool servers over MCP stdio."""

import argparse

from mcp.server.fastmcp import FastMCP

from fixtures import TOOLS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=TOOLS)
    tool = TOOLS[parser.parse_args().tool]
    server = FastMCP(tool.name)
    server.tool(name=tool.name, description=tool.description)(tool.call)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
