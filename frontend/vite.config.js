import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

export default defineConfig({
	plugins: [tailwindcss(), sveltekit()],
	build: {
		cssTarget: ['chrome123', 'edge123', 'firefox120', 'safari17.5']
	},
	server: {
		proxy: Object.fromEntries(
			['/api', '/mcp', '/.well-known'].map((path) => [
				path,
				{ target: process.env.API_PROXY || 'http://localhost:8000', changeOrigin: true }
			])
		)
	}
});
