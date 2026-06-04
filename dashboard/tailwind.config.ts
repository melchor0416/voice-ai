import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{js,ts,jsx,tsx}", "./components/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0d0f12",
        bg2: "#141720",
        bg3: "#1c2030",
        bg4: "#232840",
        border: "rgba(255,255,255,0.08)",
        text: "#e8eaf0",
        text2: "#8b90a8",
        text3: "#555c78",
        amber: "#f4a538",
        green: "#4eca8b",
        blue: "#5b9cf6",
        red: "#f06b6b",
        purple: "#a78bfa",
        teal: "#22d3ee",
        pink: "#f472b6",
      },
      fontFamily: {
        mono: [
          "ui-monospace",
          "SF Mono",
          "Fira Code",
          "Cascadia Code",
          "monospace",
        ],
      },
    },
  },
  plugins: [],
};

export default config;
