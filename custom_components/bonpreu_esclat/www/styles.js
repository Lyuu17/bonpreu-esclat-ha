// How the card looks.
export const CSS = `
ha-card{padding:16px}
input.q{width:100%;box-sizing:border-box;padding:12px;font:inherit;color:var(--primary-text-color);background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:12px}
h3{margin:16px 0 4px;font-size:.9em;font-weight:500;color:var(--secondary-text-color)}
.row{display:flex;align-items:center;gap:12px;min-height:52px}
.row img,.prod img,.ph{width:40px;height:40px;border-radius:8px;object-fit:contain;background:#fff;flex:none}
.ph{background:var(--secondary-background-color);color:var(--secondary-text-color);display:flex;align-items:center;justify-content:center}
.main{flex:1;min-width:0;text-align:left;background:none;border:0;font:inherit;color:inherit;padding:6px 0}
button.main{cursor:pointer}
.main .n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.changes{margin:8px 0;padding:8px 8px 8px 28px;border-left:3px solid var(--warning-color);overflow-wrap:anywhere}
.sub{font-size:.85em;color:var(--secondary-text-color)}
.up{color:var(--error-color)}.down{color:var(--success-color)}
.add{width:44px;height:44px;border-radius:50%;border:0;font-size:22px;cursor:pointer;background:var(--primary-color);color:var(--text-primary-color);flex:none}
.add.done{background:var(--success-color)}
td .add{width:36px;height:36px}
.detail{padding:4px 0 12px 52px;font-size:.9em}
.detail svg{width:100%;height:64px}
.detail label{display:flex;gap:8px;align-items:center;margin-top:8px}
.detail select{max-width:100%;font:inherit;margin-top:8px}
details{border-top:1px solid var(--divider-color)}
summary{padding:12px 0;cursor:pointer}
.month>summary{font-weight:500}
.month>details{margin-left:16px}
.monthline{display:inline-flex;flex-wrap:wrap;justify-content:space-between;gap:0 12px;width:calc(100% - 24px);vertical-align:top}
table{width:100%;border-collapse:collapse;font-size:.9em}
th,td{padding:6px 0 6px 12px;text-align:right;white-space:nowrap}
th{font-weight:500;color:var(--secondary-text-color);border-bottom:1px solid var(--divider-color)}
th:first-child,td:first-child{padding-left:0;text-align:left;white-space:normal;overflow-wrap:anywhere;width:100%}
.prod{display:flex;gap:12px;align-items:center}
.extras{border-top:2px solid var(--divider-color);margin:8px 0 16px;padding-top:8px}
.extra{display:flex;justify-content:space-between;padding:4px 0;font-weight:500}
.extra.sum{font-size:1.1em;font-weight:700}
.item{display:flex;gap:12px;align-items:center;cursor:pointer}
.item input{width:22px;height:22px;flex:none}
.item.done{text-decoration:line-through;color:var(--secondary-text-color)}
.steps{display:flex;align-items:center;justify-content:flex-end}
.step{width:36px;height:36px;border-radius:50%;border:1px solid var(--divider-color);background:none;color:inherit;font-size:20px;cursor:pointer;flex:none}
.qty{min-width:20px;text-align:center}
.total{display:flex;justify-content:space-between;border-top:1px solid var(--divider-color);margin-top:8px;padding-top:12px;font-size:1.2em;font-weight:500}
.clear{background:none;border:0;color:var(--primary-color);font:inherit;padding:12px 0;cursor:pointer}
.offer{font-size:.85em;color:var(--success-color)}
.pick{padding:6px 0}
.cta{display:block;width:100%;margin-top:12px;min-height:44px;border:0;border-radius:22px;background:var(--primary-color);color:var(--text-primary-color,#fff);font:inherit;font-weight:500;cursor:pointer}
.ctas{display:flex;flex-wrap:wrap;gap:0 12px}
.ctas .cta{flex:1 1 140px;width:auto;padding:0 16px}
a.cta{text-align:center;display:flex;align-items:center;justify-content:center;text-decoration:none;box-sizing:border-box}
.cta.plain{background:none;color:var(--primary-color);border:1px solid var(--primary-color)}
.cta:disabled{opacity:.5;cursor:default}
.status{display:flex;align-items:center;gap:10px;padding:12px 0;color:var(--secondary-text-color)}
.spin{width:18px;height:18px;flex:none;box-sizing:border-box;border:2px solid var(--divider-color);border-top-color:var(--primary-color);border-radius:50%;animation:spin 1s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.msg{padding:12px 0;color:var(--secondary-text-color)}`;
