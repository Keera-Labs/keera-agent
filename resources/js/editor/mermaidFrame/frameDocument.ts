export function buildFrameCsp(scriptNonce: string): string {
    return [
        "default-src 'none'",
        `script-src 'nonce-${scriptNonce}'`,
        "style-src 'unsafe-inline'",
        'img-src data:',
        'font-src data:',
        "connect-src 'none'",
        "frame-src 'none'",
        "form-action 'none'",
        "base-uri 'none'",
    ].join('; ')
}

function escapeForInlineScript(code: string): string {
    return code.replace(/<(\/script|!--)/gi, '<\\$1')
}

export function buildFrameDocument(script: string, scriptNonce: string): string {
    return [
        '<!doctype html><html><head><meta charset="utf-8">',
        `<meta http-equiv="Content-Security-Policy" content="${buildFrameCsp(scriptNonce)}">`,
        '</head><body>',
        `<script nonce="${scriptNonce}">${escapeForInlineScript(script)}</script>`,
        '</body></html>',
    ].join('')
}
