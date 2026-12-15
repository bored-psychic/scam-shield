import type { IndexHtmlTransformContext, Logger, Plugin, PreviewServer, ResolvedConfig } from "vite";

export default function pages(): Omit<Plugin, "configResolved" | "transformIndexHtml" | "configurePreviewServer"> & {
  configResolved(config: Pick<ResolvedConfig, "command"> & { logger: Pick<Logger, "warn"> }): void;
  transformIndexHtml(html: string, context?: Pick<IndexHtmlTransformContext, "path" | "bundle">): Promise<string>;
  configurePreviewServer(server: PreviewServer): () => void;
};
