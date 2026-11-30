// PDW 前端 ESLint flat config
// 依据：TAD V26.1106.7 §4 提交门禁 lint(ruff / eslint)
// 工具链：ESLint 10 + typescript-eslint 8 + eslint-plugin-vue 10（Vue 3 + TS + Vite）
import js from '@eslint/js'
import globals from 'globals'
import tseslint from 'typescript-eslint'
import pluginVue from 'eslint-plugin-vue'

export default [
  { ignores: ['dist/**', 'node_modules/**'] },

  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...pluginVue.configs['flat/recommended'],

  // .vue 的 <script lang="ts"> 交给 TS parser
  // （vue-eslint-parser 由上面的 pluginVue flat/recommended 提供）
  {
    files: ['**/*.vue'],
    languageOptions: {
      parserOptions: { parser: tseslint.parser },
    },
  },

  // 浏览器 / Node 两套全局变量分开，避免 no-undef 误报
  {
    files: ['src/**/*.{js,ts,vue}'],
    languageOptions: { globals: globals.browser },
  },
  {
    files: ['vite.config.ts', 'eslint.config.js'],
    languageOptions: { globals: globals.node },
  },

  // 纯排版规则不纳入门禁：Vue 模板的属性换行与自闭合风格交给编辑器 / Prettier。
  // 这两条只作用于脚手架自带的示例组件，会在空跑时产生 46 条无业务含义的 warning。
  // 语义类规则（no-undef、no-unused-vars、vue 逻辑规则等）全部保留。
  {
    files: ['**/*.vue'],
    rules: {
      'vue/max-attributes-per-line': 'off',
      'vue/html-self-closing': 'off',
    },
  },
]
