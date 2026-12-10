const DSML_MARKER = /<\s*\|{1,2}\s*DSML\b/i;
const XML_TOOL_MARKER = /<\/?\s*(?:tool_calls?|function_calls?|invoke|parameter|command)(?=[\s/>])/i;
const SHELL_TOOL_MARKER = /<\/?\s*(?:bash|shell|powershell|pwsh)(?=[\s/>])/i;

export function containsWechatToolMarkup(text) {
  const normalized = String(text ?? '').normalize('NFKC').replace(/&lt;/gi, '<').replace(/&gt;/gi, '>');
  return DSML_MARKER.test(normalized) || XML_TOOL_MARKER.test(normalized) || SHELL_TOOL_MARKER.test(normalized);
}

export const wechatToolMarkupNotice =
  '老大，本鱼这轮收到的是工具标记，没拿到可发的结果，先停在这。要继续的话可以发 /new 再问一次。';
