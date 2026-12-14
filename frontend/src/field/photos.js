// Photos taken on site (progress, expense receipts, delivery challans; prototype S498).
//
// A photo is resized on the phone to a JPEG of at most 1400px (a site photo straight off a phone
// camera is several MB on a weak connection) and kept as a data URL until the record it belongs
// to is saved. Then each is uploaded as a private File attached to that record, as the full app
// attaches files (Frappe's upload_file).
import { getFrappeHost } from "@/utils/session";
import { postWithCsrfRetry } from "@/utils/frappeRequest";

export const SITE_PHOTO = { maxDimension: 1400, quality: 0.8, maxBytes: 20 * 1024 * 1024 };

function loadImage(file) {
	return new Promise((resolve, reject) => {
		const url = URL.createObjectURL(file);
		const img = new Image();
		img.onload = () => {
			URL.revokeObjectURL(url);
			resolve(img);
		};
		img.onerror = () => {
			URL.revokeObjectURL(url);
			reject(new Error("unreadable"));
		};
		img.src = url;
	});
}

/** { ok: true, photo: {id, url, fileName, mime, size} } | { ok: false, reason } */
export async function readSitePhoto(file, id) {
	if (!file.type.startsWith("image/")) return { ok: false, reason: "not-image" };
	if (file.size > SITE_PHOTO.maxBytes) return { ok: false, reason: "too-big" };
	let img;
	try {
		img = await loadImage(file);
	} catch {
		return { ok: false, reason: "unreadable" };
	}
	const scale = Math.min(1, SITE_PHOTO.maxDimension / Math.max(img.width, img.height));
	const canvas = document.createElement("canvas");
	canvas.width = Math.round(img.width * scale);
	canvas.height = Math.round(img.height * scale);
	canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
	const url = canvas.toDataURL("image/jpeg", SITE_PHOTO.quality);
	return {
		ok: true,
		photo: {
			id,
			url,
			fileName: `${file.name.replace(/\.[^.]+$/, "") || "photo"}.jpg`,
			mime: "image/jpeg",
			size: Math.round((url.length * 3) / 4),
		},
	};
}

async function dataUrlToBlob(url) {
	return (await fetch(url)).blob();
}

/** Upload one photo as a private File attached to doctype/name; returns the File's url. */
export async function uploadSitePhoto(photo, doctype, name) {
	const form = new FormData();
	form.append("file", await dataUrlToBlob(photo.url), photo.fileName);
	form.append("is_private", "1");
	form.append("doctype", doctype);
	form.append("docname", name);
	// A stale token (the session changed under the tab) is refreshed and the upload retried once.
	const response = await postWithCsrfRetry(`${getFrappeHost()}/api/method/upload_file`, form);
	if (!response.ok) throw new Error(`upload failed (${response.status})`);
	return (await response.json())?.message?.file_url;
}

/** Upload every photo to the record; returns the File urls. */
export async function uploadSitePhotos(photos, doctype, name) {
	const urls = [];
	for (const photo of photos || []) urls.push(await uploadSitePhoto(photo, doctype, name));
	return urls;
}
