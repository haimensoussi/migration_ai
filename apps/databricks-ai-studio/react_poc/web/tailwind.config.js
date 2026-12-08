/** Charte DISCOVERY : fond blanc, vert #76B900, violet #764BA2, orange #E9A23B, textes et icones #20251C. */
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: { green: "#76B900", purple: "#764BA2", orange: "#E9A23B" },
        ink: "#20251C",
        hair: "#E3E5DF",
        muted: "#5B6156",
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
      },
      fontFamily: { sans: ["Segoe UI", "Inter", "system-ui", "-apple-system", "Roboto", "sans-serif"] },
      fontSize: { xxs: ["11px", "14px"] },
      borderRadius: { lg: "10px", md: "8px", sm: "6px" },
    },
  },
  plugins: [],
};
