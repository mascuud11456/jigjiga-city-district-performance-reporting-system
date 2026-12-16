import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: { 50: "#eef4fc", 100: "#cce3fd", 500: "#257de0", 600: "#1b64be", 700: "#0e3d7e", 900: "#0a2a57" },
      },
      fontFamily: { sans: ["Noto Sans", "Noto Sans Ethiopic", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
} satisfies Config;
