// How the card looks.
export const CSS = `
ha-card{padding:16px}
input.q{width:100%;box-sizing:border-box;padding:12px;font:inherit;color:var(--primary-text-color);background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:12px}
h3{margin:16px 0 4px;font-size:.9em;font-weight:500;color:var(--secondary-text-color)}
.row{display:flex;align-items:center;gap:12px;min-height:52px}
.row img,.row .ph{width:40px;height:40px;border-radius:8px;object-fit:contain;background:#fff;flex:none}
.row .ph{background:var(--secondary-background-color);color:var(--secondary-text-color);display:flex;align-items:center;justify-content:center}
.main{flex:1;min-width:0;text-align:left;background:none;border:0;font:inherit;color:inherit;padding:6px 0}
button.main{cursor:pointer}
.main .n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sub{font-size:.85em;color:var(--secondary-text-color)}
.up{color:var(--error-color)}.down{color:var(--success-color)}
.add{width:44px;height:44px;border-radius:50%;border:0;font-size:22px;cursor:pointer;background:var(--primary-color);color:var(--text-primary-color);flex:none}
.add.done{background:var(--success-color)}
.detail{padding:4px 0 12px 52px;font-size:.9em}
.detail svg{width:100%;height:64px}
.detail label{display:flex;gap:8px;align-items:center;margin-top:8px}
.detail select{max-width:100%;font:inherit;margin-top:8px}
details{border-top:1px solid var(--divider-color)}
summary{padding:12px 0;cursor:pointer}
.line{display:flex;justify-content:space-between;gap:12px;padding:4px 0;font-size:.9em}
.line span:last-child{white-space:pre}
details .line:last-child{padding-bottom:12px}
.msg{padding:12px 0;color:var(--secondary-text-color)}`;
