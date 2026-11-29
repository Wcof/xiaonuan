#!/usr/bin/env node
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { XiaoNuanServer } from './server.js';

async function main() {
    const server = new XiaoNuanServer();
    const transport = new StdioServerTransport();
    // stdin carries JSON-RPC tool arguments and user memory text; never echo it to logs.
    await server.connect(transport);
    console.error('[xiaonuan] MCP server connected (stdio). Press Ctrl+C to stop.');
    if (process.env.XIAONUAN_HEARTBEAT === '1') {
        setInterval(() => {
            const s = server.getStats();
            const last = s.lastOkAt === null ? 'never' : new Date(s.lastOkAt).toISOString();
            console.error(
                `[xiaonuan] heartbeat: calls=${s.calls} ok=${s.ok} failed=${s.failed} last_ok=${last}`
            );
        }, 10000);
    }
    process.stdin.resume();
}

main().catch((error) => {
    console.error('Fatal error in main():', error);
    process.exit(1);
});
