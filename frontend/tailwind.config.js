import containerQueries from "@tailwindcss/container-queries";
import animate from "tailwindcss-animate";

const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** Colours are named for their job and come from nautical charts. `flag` (land buff) means one thing only: a person has to act. */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    screens: { sm: "640px", md: "768px", lg: "1024px", xl: "1280px", "2xl": "1536px" },
    extend: {
      colors: {
        ground: token("ground"),
        panel: token("panel"),
        sunken: token("sunken"),
        ink: token("ink"),
        muted: token("muted"),
        line: token("line"),
        edge: token("edge"),
        hull: { DEFAULT: token("hull"), deep: token("hull-deep"), ink: token("hull-ink"), muted: token("hull-muted") },
        action: { DEFAULT: token("action"), hover: token("action-hover"), ink: token("action-ink"), soft: token("action-soft") },
        flag: { DEFAULT: token("flag"), ink: token("flag-ink"), soft: token("flag-soft"), text: token("flag-text") },
        over: { DEFAULT: token("over"), soft: token("over-soft") },
        clear: { DEFAULT: token("clear"), soft: token("clear-soft") },
        sea: { DEFAULT: token("sea"), shoal: token("sea-shoal"), text: token("sea-text") },
        land: { DEFAULT: token("land"), coast: token("land-coast") },
        transit: { DEFAULT: token("transit"), soft: token("transit-soft") },
      },
      fontFamily: {
        sans: ['"Archivo Variable"', "system-ui", "sans-serif"],
        /* The same face, set wide: see .font-head in index.css. */
        head: ['"Archivo Variable"', "system-ui", "sans-serif"],
        ref: ['"Archivo Variable"', "system-ui", "sans-serif"],
      },
      fontSize: {
        xs: ["12px", "16px"],
        sm: ["13px", "19px"],
        base: ["14px", "21px"],
        md: ["15px", "23px"],
        lg: ["17px", "24px"],
        xl: ["20px", "26px"],
        "2xl": ["26px", "31px"],
        "3xl": ["36px", "40px"],
        "4xl": ["50px", "52px"],
      },
      borderRadius: { none: "0", sm: "5px", DEFAULT: "8px", md: "12px", lg: "16px", full: "9999px" },
      boxShadow: { pop: "0 18px 50px -12px rgb(var(--shadow) / 0.35), 0 2px 6px rgb(var(--shadow) / 0.10)" },
      transitionDuration: { DEFAULT: "120ms" },
    },
  },
  plugins: [animate, containerQueries],
};
