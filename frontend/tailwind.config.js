import animate from "tailwindcss-animate";

const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** Colours are named for their job. `flag` (placard yellow) means one thing only: a person has to act. */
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
        transit: { DEFAULT: token("transit"), soft: token("transit-soft") },
      },
      fontFamily: {
        sans: ['"IBM Plex Sans Variable"', "system-ui", "sans-serif"],
        head: ['"Barlow Condensed"', '"IBM Plex Sans Variable"', "sans-serif"],
        ref: ['"B612 Mono"', "ui-monospace", "monospace"],
      },
      fontSize: {
        xs: ["12px", "16px"],
        sm: ["13px", "18px"],
        base: ["14px", "20px"],
        md: ["15px", "22px"],
        lg: ["17px", "24px"],
        xl: ["20px", "26px"],
        "2xl": ["26px", "30px"],
        "3xl": ["34px", "38px"],
        "4xl": ["44px", "46px"],
      },
      borderRadius: { none: "0", sm: "2px", DEFAULT: "3px", md: "4px", lg: "6px", full: "9999px" },
      boxShadow: { pop: "0 8px 28px -6px rgb(var(--shadow) / 0.28), 0 1px 3px rgb(var(--shadow) / 0.12)" },
      transitionDuration: { DEFAULT: "120ms" },
    },
  },
  plugins: [animate],
};
