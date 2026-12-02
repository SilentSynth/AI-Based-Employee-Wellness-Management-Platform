/** @type {import('next').NextConfig} */
const { PHASE_DEVELOPMENT_SERVER } = require("next/constants");

const nextConfig = (phase) => ({
  reactStrictMode: true,
  // A production build must not overwrite files served by a running dev server.
  distDir: process.env.NEXT_DIST_DIR || (phase === PHASE_DEVELOPMENT_SERVER ? ".next-dev" : ".next"),
  productionBrowserSourceMaps: false,
  webpack: (config, { isServer }) => {
    // Ignore missing source map warnings (e.g., mappings.wasm) in development
    config.ignoreWarnings = [
      /Failed to parse source map/,
      /ENOENT: no such file or directory.*mappings\.wasm/,
    ];
    return config;
  },
});

module.exports = nextConfig;
