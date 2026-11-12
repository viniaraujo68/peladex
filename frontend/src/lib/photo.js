const PHOTO_SIZE = 400;
const MAX_PHOTO_BYTES = 200 * 1024;
const QUALITIES = [0.85, 0.7, 0.55, 0.4];

/**
 * @param {HTMLCanvasElement} canvas
 * @param {string} type
 * @param {number} quality
 * @returns {Promise<Blob|null>}
 */
const toBlob = (canvas, type, quality) =>
	new Promise((resolve) => canvas.toBlob(resolve, type, quality));

/** @param {HTMLCanvasElement} canvas @param {number} quality */
async function encode(canvas, quality) {
	const webp = await toBlob(canvas, 'image/webp', quality);
	if (webp?.type === 'image/webp') return webp;
	return toBlob(canvas, 'image/jpeg', quality);
}

/** @param {Blob} blob */
async function toBase64(blob) {
	const bytes = new Uint8Array(await blob.arrayBuffer());
	let binary = '';
	for (let i = 0; i < bytes.length; i += 0x8000) {
		binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
	}
	return btoa(binary);
}

/**
 * @param {Blob} file
 * @returns {Promise<string>} the encoded image, in base64
 */
export async function shrinkPhoto(file) {
	const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
	const side = Math.min(bitmap.width, bitmap.height);
	const size = Math.min(PHOTO_SIZE, side);
	const canvas = document.createElement('canvas');
	canvas.width = size;
	canvas.height = size;
	const context = /** @type {CanvasRenderingContext2D} */ (canvas.getContext('2d'));
	context.drawImage(
		bitmap,
		(bitmap.width - side) / 2,
		(bitmap.height - side) / 2,
		side,
		side,
		0,
		0,
		size,
		size
	);
	bitmap.close();
	for (const quality of QUALITIES) {
		const blob = await encode(canvas, quality);
		if (blob && blob.size <= MAX_PHOTO_BYTES) return toBase64(blob);
	}
	throw new Error('photo_too_large');
}

/**
 * @param {number|string} groupId
 * @param {number|string} playerId
 * @param {string|null} version
 */
export function ownerPhotoUrl(groupId, playerId, version) {
	return version ? `/api/groups/${groupId}/players/${playerId}/photo?v=${version}` : null;
}

/**
 * @param {string} slug
 * @param {number|string} playerId
 * @param {string|null} version
 * @param {string|null} token
 */
export function publicPhotoUrl(slug, playerId, version, token) {
	if (!version) return null;
	const query = [token ? `t=${encodeURIComponent(token)}` : '', `v=${version}`]
		.filter(Boolean)
		.join('&');
	return `/api/public/${encodeURIComponent(slug)}/players/${playerId}/photo?${query}`;
}
