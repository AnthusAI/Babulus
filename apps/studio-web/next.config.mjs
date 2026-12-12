import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const nextConfig = {
  experimental: {
    externalDir: true,
  },
  transpilePackages: ["@babulus/renderer", "@babulus/shared", "@videoml/player", "@videoml/stdlib"],
  output: "standalone",
  // Amplify ignores host redirect rules for server-rendered apps, so the old address redirects here.
  // The embed script is rebuilt on every deploy, so the unversioned path is cached briefly.
  // A breaking change ships under a new major path (/embed/v2/...), never under v1.
  async headers() {
    return [
      {
        source: "/embed/v1/babulus.js",
        headers: [{ key: "Cache-Control", value: "public, max-age=300, s-maxage=300" }],
      },
    ];
  },
  async redirects() {
    return [
      {
        source: "/:path*",
        has: [{ type: "host", value: "babulus.anth.us" }],
        destination: "https://babul.us/:path*",
        permanent: false,
      },
    ];
  },
  webpack: (config) => {
    const rootNodeModules = path.resolve(__dirname, "..", "..", "node_modules");
    const rendererRoot = path.resolve(__dirname, "..", "..", "packages", "renderer");
    const sharedRoot = path.resolve(__dirname, "..", "..", "packages", "shared");
    // Allow importing .ts files as .js (for ESM module resolution)
    config.resolve.extensionAlias = {
      ".js": [".js", ".ts", ".tsx"],
      ".jsx": [".jsx", ".tsx"],
      ".mjs": [".mjs", ".mts"],
      ".cjs": [".cjs", ".cts"],
    };
    config.resolve.modules = [...(config.resolve.modules ?? []), rootNodeModules];
    config.resolve.alias = {
      ...(config.resolve.alias ?? {}),
      "@babulus/renderer": rendererRoot,
      "@babulus/shared": sharedRoot,
      graphql: path.resolve(rootNodeModules, "graphql"),
    };
    return config;
  },
};

export default nextConfig;
