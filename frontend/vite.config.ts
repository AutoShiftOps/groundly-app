import { defineConfig } from 'vite'
import path from 'path'
import { fileURLToPath } from 'url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'

const configDir = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      // Alias @ to the src directory
      '@': path.resolve(configDir, './src'),
    },
  },

  // File types to support raw imports. Never add .css, .tsx, or .ts files to this.
  assetsInclude: ['**/*.svg', '**/*.csv'],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('/node_modules/')) return undefined

          if (/\/node_modules\/(react|react-dom|scheduler)\//.test(id)) return 'react-vendor'
          if (/\/node_modules\/three\/build\/three\.core\.js$/.test(id)) return 'three-core'
          if (id.includes('/node_modules/three/')) return 'three-runtime'

          const reactPdfPackage = id.match(/\/node_modules\/@react-pdf\/([^/]+)/)?.[1]
          if (reactPdfPackage === 'hyphenate') return 'pdf-hyphenation'
          if (reactPdfPackage === 'reconciler') return 'pdf-reconciler'
          if (reactPdfPackage) return 'pdf-core'

          if (/\/node_modules\/(fontkit|restructure|unicode-properties|unicode-trie|brotli)\//.test(id)) {
            return 'pdf-font-data'
          }
          if (/\/node_modules\/(pdfkit|linebreak|yoga-layout)\//.test(id)) {
            return 'pdf-layout-runtime'
          }

          return undefined
        },
      },
    },
  },
})
