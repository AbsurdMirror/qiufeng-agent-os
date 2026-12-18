import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { search, impact } from "./library.ts";
const [action, ...words] = process.argv.slice(2);
const query = words.join(" ");
if (action === "search") console.log(search(query));
else if (action === "impact") console.log(impact(query));
else {
  const config = readFileSync(".codex/config.toml", "utf8");
  for (const [, name, raw] of config.matchAll(
    /\[mcp_servers\.(\w+)\]\ncommand = "node"\nargs = (.*)/g,
  )) {
    const client = new Client({ name: "frontier-smoke", version: "1" });
    const web = createServer((_, res) => res.end("<h1>FrontierTest</h1>"));
    try {
      await client.connect(
        new StdioClientTransport({
          command: process.execPath,
          args: JSON.parse(raw),
          env:
            name === "context7"
              ? (Object.fromEntries(
                  Object.entries(process.env).filter(([k]) =>
                    [
                      "HTTPS_PROXY",
                      "HTTP_PROXY",
                      "NODE_EXTRA_CA_CERTS",
                    ].includes(k),
                  ),
                ) as Record<string, string>)
              : undefined,
        }),
      );
      console.log(
        name,
        (await client.listTools()).tools.map((t) => t.name).join(" "),
      );
      async function check(
        tool: string,
        args: Record<string, string>,
        needle: string,
      ) {
        const r = await client.callTool(
          { name: tool, arguments: args },
          undefined,
          { timeout: 20000 },
        );
        let output = JSON.stringify(r.content);
        const match = output.match(/\.local\/browser\/page-[0-9TZ.-]+\.yml/);
        if (tool === "browser_navigate" && match)
          output += readFileSync(match[0], "utf8");
        if (r.isError || !output.toLowerCase().includes(needle.toLowerCase()))
          throw Error(output.slice(0, 5000));
        console.log(tool, "OK");
      }
      if (name === "frontier_memory")
        await check("search_nodes", { query: "公平" }, "R3");
      if (name === "frontier") {
        await check("knowledge_search", { query: "游戏平衡" }, "game-design");
        await check("change_impact", { id: "R3" }, "T3");
      }
      if (action === "live" && name === "context7") {
        await check(
          "resolve-library-id",
          { libraryName: "vue", query: "Vue composition API" },
          "/vue",
        );
        await check(
          "query-docs",
          {
            libraryId: "/vuejs/docs",
            query: "How to use ref in Vue composition API",
          },
          "ref(",
        );
      }
      if ((action === "live" || action === "ui") && name === "frontier_ui") {
        await new Promise<void>((ok, fail) =>
          web.once("error", fail).listen(3000, "127.0.0.1", ok),
        );
        await check(
          "browser_navigate",
          { url: "http://127.0.0.1:3000" },
          "FrontierTest",
        );
      }
    } catch (e) {
      console.error(String(e));
      process.exitCode = 1;
    } finally {
      web.close();
      await client.close();
    }
  }
}
