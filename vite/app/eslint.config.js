import js from '@eslint/js'
import globals from 'globals'
import react from 'eslint-plugin-react'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'

export default [
  { ignores: ['dist'] },
  {
    files: ['**/*.{js,jsx}'],
    languageOptions: {
      ecmaVersion: 2020,
      globals: globals.browser,
      parserOptions: {
        ecmaVersion: 'latest',
        ecmaFeatures: { jsx: true },
        sourceType: 'module',
      },
    },
    plugins: {
      react,
      'react-hooks': reactHooks,
      'react-refresh': reactRefresh,
    },
    rules: {
      ...js.configs.recommended.rules,
      ...reactHooks.configs.recommended.rules,
      // jsx-uses-vars is the ONE rule taken from
      // eslint-plugin-react: it marks a component as used
      // when it appears in JSX, so an unused component
      // import is a real error instead of being hidden by
      // an ignore-everything-capitalised pattern
      'react/jsx-uses-vars': 'error',
      'no-unused-vars': ['error', { varsIgnorePattern: '^_' }],
      'react-refresh/only-export-components': [
        'warn',
        {
          allowConstantExport: true,
          // The one deliberate non-component export living
          // beside a component: AuthProvider's useAuth, the
          // session context's own reader, kept next to the
          // provider that fills it
          allowExportNames: ['useAuth'],
        },
      ],
    },
  },
  // Test files run in node (vitest) — process, __dirname and
  // co are real there — and fast refresh never loads a test
  // file, so its support modules may export helpers next to
  // components
  {
    files: ['tests/**/*.{js,jsx}'],
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    rules: { 'react-refresh/only-export-components': 'off' },
  },
]
