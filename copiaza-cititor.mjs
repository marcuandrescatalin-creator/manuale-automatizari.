import {cpSync,mkdirSync} from 'node:fs';
const src='node_modules/pdfjs-dist/',dst='site/pdfjs/';
mkdirSync(dst,{recursive:true});
for(const f of ['build/pdf.mjs','build/pdf.worker.mjs','cmaps','standard_fonts','LICENSE'])cpSync(src+f,dst+f,{recursive:true});
