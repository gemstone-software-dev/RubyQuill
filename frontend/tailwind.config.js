/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          50: "var(--rq-ink-50)",
          100: "var(--rq-ink-100)",
          200: "var(--rq-ink-200)",
          300: "var(--rq-ink-300)",
          500: "var(--rq-ink-500)",
          700: "var(--rq-ink-700)",
          800: "var(--rq-ink-800)",
          900: "var(--rq-ink-900)",
        },
        paper: {
          DEFAULT: "var(--rq-paper)",
          muted: "var(--rq-paper-muted)",
        },
        quill: {
          500: "#b42318",
          600: "#912018",
        },
      },
      fontFamily: {
        display: ['"Source Serif 4"', "Georgia", "serif"],
        sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"],
        prose: ['"Source Serif 4"', "Georgia", "serif"],
      },
    },
  },
  plugins: [],
};
