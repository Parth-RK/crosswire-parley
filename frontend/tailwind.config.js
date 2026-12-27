/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        noir: {
          950: "#040607",
          900: "#080c0e",
          850: "#0b1114",
          800: "#10181c",
          700: "#18242a",
          600: "#24343c",
          500: "#3b525d",
          400: "#7ea194",
          300: "#9ab7ab",
          200: "#c2d6ce",
          100: "#dbe8e2",
          50: "#f1f7f4",
        },
        crt: {
          DEFAULT: "#58ffa1",
          dim: "#2fd47a",
          dark: "#123a25",
        },
        alert: {
          DEFAULT: "#ff5d5d",
          dim: "#d93b3b",
        },
        gold: "#e8c46a",
      },
      // Keep dark border/surface tokens above while lifting dim text tokens to WCAG AA (>= 4.5:1 on noir-800..950).
      textColor: {
        noir: {
          600: "#688a7d",
          500: "#78988c",
        },
      },
      fontFamily: {
        mono: [
          "JetBrains Mono",
          "IBM Plex Mono",
          "Cascadia Code",
          "Consolas",
          "ui-monospace",
          "monospace",
        ],
        display: ["Bebas Neue", "Oswald", "Impact", "Haettenschweiler", "sans-serif"],
      },
      boxShadow: {
        crt: "0 0 22px rgba(88, 255, 161, 0.18), inset 0 0 18px rgba(0, 0, 0, 0.65)",
        alert: "0 0 24px rgba(255, 93, 93, 0.28)",
      },
      keyframes: {
        flicker: {
          "0%, 100%": { opacity: "1" },
          "45%": { opacity: "0.97" },
          "48%": { opacity: "0.7" },
          "50%": { opacity: "0.95" },
          "73%": { opacity: "0.85" },
        },
        "pulse-red": {
          "0%, 100%": { boxShadow: "0 0 0 0 rgba(255, 93, 93, 0.35)" },
          "50%": { boxShadow: "0 0 0 10px rgba(255, 93, 93, 0)" },
        },
        "rise-in": {
          "0%": { opacity: "0", transform: "translateY(10px) scale(0.985)" },
          "100%": { opacity: "1", transform: "translateY(0) scale(1)" },
        },
        "green-flash": {
          "0%": { opacity: "0", backgroundColor: "rgba(88,255,161,0.65)" },
          "18%": { opacity: "1" },
          "100%": { opacity: "0", backgroundColor: "rgba(88,255,161,0)" },
        },
        "scrub-flash": {
          "0%": { transform: "translateX(-100%)", opacity: "0" },
          "20%": { opacity: "0.9" },
          "80%": { opacity: "0.7" },
          "100%": { transform: "translateX(100%)", opacity: "0" },
        },
      },
      animation: {
        flicker: "flicker 6s infinite",
        "pulse-red": "pulse-red 1.4s ease-in-out infinite",
        "rise-in": "rise-in 320ms ease-out both",
        "green-flash": "green-flash 900ms ease-out both",
        "scrub-flash": "scrub-flash 750ms ease-out both",
      },
    },
  },
  plugins: [],
};
