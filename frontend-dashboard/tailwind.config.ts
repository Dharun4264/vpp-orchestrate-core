import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        vpp: {
          bg: "#0b1220",
          panel: "#111827",
          border: "#1f2937",
          accent: "#f59e0b",
          solar: "#fbbf24",
          wind: "#38bdf8",
          load: "#f87171",
          battery: "#34d399",
        },
      },
      boxShadow: {
        glow: "0 0 40px rgba(245, 158, 11, 0.12)",
      },
    },
  },
  plugins: [],
};

export default config;
