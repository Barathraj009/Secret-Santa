export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        pine: { DEFAULT: "#0f3d2e", dark: "#0a2a20", light: "#1d5a44" },
        crimson: { DEFAULT: "#b3262e", dark: "#8f1d24" },
        cream: { DEFAULT: "#fbf6ea", dark: "#f1e8d2" },
        gold: { DEFAULT: "#c9a24b", light: "#e6cd8a" },
      },
      fontFamily: {
        display: ["Georgia", "Cambria", "Times New Roman", "serif"],
        sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "Roboto", "sans-serif"],
      },
    },
  },
  plugins: [],
};
