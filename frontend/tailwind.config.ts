import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: "#111827",
        panel: "#172033",
        accent: "#72E0B0",
      },
    },
  },
  plugins: [],
};

export default config;
