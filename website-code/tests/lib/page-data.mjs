// The JSON a built page carries inline (build.py::render_pages): problems.html its bank-data, propose.html its
// propose-data.  Throws when the page or its script is missing.  Python twin: check_public_build.py::page_data.
import { readFileSync } from 'node:fs';

export function pageData(file, id) {
  const html = readFileSync(file, 'utf8');
  const m = new RegExp(`<script\\b[^>]*\\bid="${id}"[^>]*>([^]*?)</script>`).exec(html);
  if (!m) throw new Error(`${file} carries no <script type="application/json" id="${id}">`);
  return JSON.parse(m[1]);
}
