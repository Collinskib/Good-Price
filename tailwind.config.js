/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./templates/**/*.html",
    "./static/js/**/*.js",
  ],
  theme: {
    extend: {
      screens: {
        'hero2col': '1296px',
      },
      colors: {
        primary: {
          DEFAULT: '#10B981',
          dark: '#059669',
          light: '#4ADE80',
        },
        secondary: {
          DEFAULT: '#064E3B',
          dark: '#022c22',
          light: '#065F46',
        },
        accent: {
          DEFAULT: '#4ADE80',
          dark: '#22c55e',
          light: '#86efac',
        },
      }
    }
  },
  plugins: [],
}
