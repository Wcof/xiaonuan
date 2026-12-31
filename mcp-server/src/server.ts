import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { ListToolsRequestSchema, CallToolRequestSchema, ListResourcesRequestSchema, ReadResourceRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import { registerIdentityTool } from './tools/identity.js';
import { registerMemoryTool } from './tools/memory.js';
import { registerPersonaTool, registerUpdateMemoryTool } from './tools/persona.js';
import { registerXiaonuanTool } from './tools/xiaonuan.js';
import { registerConfigResources } from './resources/config.js';
import { registerDataResources } from './resources/data.js';

interface ToolDefinition { name: string; description: string; inputSchema: Record<string, unknown>; }
interface ResourceDefinition { uri: string; name: string; mimeType?: string; description?: string; }
export interface ServerStats { calls: number; ok: number; failed: number; lastOkAt: number | null; }

export class XiaoNuanServer {
    private server = new Server({ name: 'xiaonuan', version: '1.0.0' }, { capabilities: { tools: {}, resources: {} } });
    private tools: ToolDefinition[] = [];
    private toolHandlers = new Map<string, (params: any) => Promise<any>>();
    private stats: ServerStats = { calls: 0, ok: 0, failed: 0, lastOkAt: null };
    private resources: ResourceDefinition[] = [];
    private resourceHandlers = new Map<string, (uri: string) => Promise<any>>();
    private resourceMimeTypes = new Map<string, string>();

    constructor() {
        this.setupHandlers();
        const addTool = (def: ToolDefinition, fn: (params: any) => Promise<any>) => { this.tools.push(def); this.toolHandlers.set(def.name, fn); };
        const addRes = (def: ResourceDefinition, fn: (uri: string) => Promise<any>) => {
            this.resources.push(def); this.resourceHandlers.set(def.uri, fn);
            if (def.mimeType) this.resourceMimeTypes.set(def.uri, def.mimeType);
        };
        for (const reg of [registerIdentityTool, registerMemoryTool, registerPersonaTool, registerUpdateMemoryTool, registerXiaonuanTool]) reg(addTool);
        registerConfigResources(addRes); registerDataResources(addRes);
    }

    private setupHandlers() {
        this.server.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: this.tools }));
        this.server.setRequestHandler(CallToolRequestSchema, async (req: any) => {
            const { name, arguments: args } = req.params, handler = this.toolHandlers.get(name);
            if (!handler) throw new Error(`Tool not found: ${name}`);
            try {
                this.stats.calls += 1;
                const res = await handler(args ?? {});
                this.stats.ok += 1; this.stats.lastOkAt = Date.now();
                return { content: [{ type: 'text', text: typeof res === 'string' ? res : JSON.stringify(res, null, 2) }] };
            } catch (e: any) {
                this.stats.failed += 1;
                return { isError: true, content: [{ type: 'text', text: `Error executing tool ${name}: ${e.message}` }] };
            }
        });
        this.server.setRequestHandler(ListResourcesRequestSchema, async () => ({ resources: this.resources }));
        this.server.setRequestHandler(ReadResourceRequestSchema, async (req: any) => {
            const { uri } = req.params, handler = this.resourceHandlers.get(uri);
            if (!handler) throw new Error(`Resource not found: ${uri}`);
            try {
                const res = await handler(uri);
                return { contents: [{ uri, mimeType: this.resourceMimeTypes.get(uri) ?? 'application/json', text: typeof res === 'string' ? res : JSON.stringify(res, null, 2) }] };
            } catch (e: any) { throw new Error(`Error reading resource ${uri}: ${e.message}`); }
        });
    }

    getStats(): ServerStats { return { ...this.stats }; }
    async connect(transport: any) { await this.server.connect(transport); }
}
