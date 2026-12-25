import containerQueries from "@tailwindcss/container-queries";
import animate from "tailwindcss-animate";

const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** Colours are named for their job. `flag` means one thing only: a person has to act. */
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
        sans: ['"Host Grotesk Variable"', "system-ui", "sans-serif"],
        /* The same face, set larger: see .font-head in index.css. */
        head: ['"Host Grotesk Variable"', "system-ui", "sans-serif"],
        ref: ['"Host Grotesk Variable"', "system-ui", "sans-serif"],
      },
      fontSize: {
        xs: ["12.5px", "18px"],
        sm: ["13.5px", "20px"],
        base: ["15px", "23px"],
        md: ["16px", "25px"],
        lg: ["18px", "26px"],
        xl: ["21px", "28px"],
        "2xl": ["28px", "34px"],
        "3xl": ["42px", "47px"],
        "4xl": ["60px", "64px"],
      },
      borderRadius: { none: "0", sm: "6px", DEFAULT: "10px", md: "14px", lg: "20px", full: "9999px" },
      boxShadow: {
        relief: "0 1px 1px rgb(var(--shadow) / 0.04), 0 14px 40px -18px rgb(var(--shadow) / 0.22)",
        pop: "0 24px 60px -16px rgb(var(--shadow) / 0.38), 0 1px 3px rgb(var(--shadow) / 0.10)",
      },
      transitionDuration: { DEFAULT: "120ms" },
    },
  },
  plugins: [animate, containerQueries],
};
