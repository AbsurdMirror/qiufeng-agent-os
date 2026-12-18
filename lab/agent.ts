import { generateText } from "ai";
import { MockLanguageModelV4 } from "ai/test";
import { encode } from "gpt-tokenizer";
import { z } from "zod";
const action = z.discriminatedUnion("action", [
  z.strictObject({ action: z.literal("wait") }),
  z.strictObject({
    action: z.literal("move"),
    target: z.enum(["forest", "town"]),
  }),
]);
export async function evaluate(reply: string, prompt: string) {
  const tokens = encode(prompt).length;
  const output = encode(reply).length;
  const model = new MockLanguageModelV4({
    doGenerate: async () => ({
      content: [{ type: "text", text: reply }],
      finishReason: { unified: "stop", raw: undefined },
      usage: {
        inputTokens: {
          total: tokens,
          noCache: tokens,
          cacheRead: undefined,
          cacheWrite: undefined,
        },
        outputTokens: { total: output, text: output, reasoning: undefined },
      },
      warnings: [],
    }),
  });
  const { text } = await generateText({ model, prompt, maxRetries: 0 });
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return { accepted: false, tokens };
  }
  return { accepted: action.safeParse(value).success, tokens };
}
