"use strict";
const query = document.querySelector("#query");
const filters = document.querySelector("#filters");
const count = document.querySelector("#count");
const results = document.querySelector("#results");
const fields = [["process","关联工序","工序"],["product","关联产品","产品"],["depth","可读范围","核验范围"]];
const fold = value => value.normalize("NFKC").trim().toLowerCase();
const split = value => value.split("；").map(part => part.trim());
const params = new URLSearchParams(location.search);
query.value = params.get("q") || "";

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function sourceCard(row) {
  const a = el("a", "", "result");
  a.href = "/source/" + encodeURIComponent(row["编号"]) + "/";
  const meta = el("div", "", "result-meta");
  meta.append(el("b",row["编号"]),el("span",row["主题"]),el("span",row["可读范围"],"proof"));
  a.append(meta,el("h3",row["能回答的问题"]),el("p",row["原始题名"]),el("span","查看资料","readlink"));
  return a;
}

function guideCard(guide) {
  const a = el("a","","result guide");
  a.href = guide.url;
  a.append(el("small",guide.label),el("h3",guide.title),el("span","开始阅读","readlink"));
  return a;
}

async function start() {
  const response = await fetch("/library-index.json", {cache:"no-cache"});
  if (!response.ok) throw Error("索引读取失败");
  const {sources,guides} = await response.json();
  for (const [key, field, name] of fields) {
    const label = el("label",name);
    const select = el("select");
    select.name = key;
    select.setAttribute("aria-label",name);
    select.add(new Option("全部"+name,""));
    const options = new Set(sources.flatMap(row=>split(row[field])));
    for (const value of Array.from(options).sort((a,b)=>a.localeCompare(b,"zh-CN"))) {
      select.add(new Option(value,value));
    }
    if (options.has(params.get(key))) select.value=params.get(key);
    label.append(select);
    filters.append(label);
    select.addEventListener("change",render);
  }
  function render() {
    const next = new URLSearchParams();
    const input = query.value.trim();
    if (input) next.set("q", input);
    const active = fields.filter(([key])=>{
      const value = filters.querySelector('[name="'+key+'"]').value;
      if (value) next.set(key,value);
      return Boolean(value);
    });
    const terms = fold(input).replace(/版型|板型/g,"板形").split(/\s+/).filter(Boolean);
    const matches = sources.filter(row => active.every(([key,field])=>split(row[field]).includes(next.get(key))) && terms.every(t=>fold(Object.values(row).join(" ")).includes(t)));
    const lessons = terms.length && !active.length ? guides.filter(g=>terms.every(t=>fold(g.text).includes(t))).sort((a,b)=>(b.url==="/sag/")-(a.url==="/sag/")) : [];
    const base = next.size ? "/?"+next.toString() : "/";
    history.replaceState(null,"",base+location.hash);
    count.textContent = "找到 "+matches.length+" 项来源"+(lessons.length?"，"+lessons.length+" 篇学习资料":"");
    results.replaceChildren(...lessons.map(guideCard),...matches.map(sourceCard));
    if (!matches.length && !lessons.length) results.append(el("p","没有找到匹配的资料。可以缩短关键词，或清除筛选。","empty"));
  }
  document.querySelector(".search").addEventListener("submit",e=>{
    e.preventDefault();
    render();
    location.hash="library";
    document.querySelector("#library").scrollIntoView();
  });
  query.addEventListener("input",render);
  document.querySelector("#clear").addEventListener("click",()=>{
    query.value="";
    for(const select of filters.querySelectorAll("select")) select.value="";
    render();
  });
  render();
}
start().catch(()=>{
  count.textContent="暂时无法读取资料。请刷新重试，或从行业地图继续查阅。";
  const link=el("a","打开行业地图");
  link.href="/map/";
  results.append(link);
});
