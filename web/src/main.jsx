import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const initialState = { preferences: {}, feedback: {} };
const attributes = [["type", "Types d’article"], ["colour", "Couleurs"], ["group", "Familles"]];
const pages = [["pour-vous", "Pour vous"], ["catalogue", "Catalogue"], ["preferences", "Préférences"], ["resultats", "Résultats"]];

async function api(path, options = {}) {
  const response = await fetch("/api" + path, {
    ...options, headers: { "Content-Type": "application/json", ...options.headers },
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.error || data.detail?.toString() || "Action impossible.");
  return data;
}

function useRequest(path, fallback) {
  const [data, setData] = useState(fallback);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(Boolean(path));
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    api(path, { signal: controller.signal }).then(setData)
      .catch(err => { if (err.name !== "AbortError") setError(err.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [path]);
  return { data, loading, error };
}

function tint(label) {
  const colors = [["black", "#2a2c28", "#ebe9e1"], ["white", "#ece7da", "#423a32"],
    ["blue", "#b5c7d2", "#2d4250"], ["pink", "#e8c1bd", "#5c3c3d"],
    ["red", "#a85555", "#fff0e9"], ["green", "#abb89a", "#343e27"],
    ["orange", "#d49566", "#472c1f"], ["purple", "#c7b5ca", "#463050"],
    ["yellow", "#e6cc83", "#514419"], ["grey", "#b9b9b0", "#373b36"],
    ["beige", "#d8c5a8", "#4a3723"], ["brown", "#9b7458", "#fcf4eb"]];
  const [, background, foreground] = colors.find(([name]) => label?.toLowerCase().includes(name)) ??
    ["other", "#d4c2a7", "#4e3e2c"];
  return { "--tile": background, "--ink": foreground };
}

function Card({ item, vote, updateVote, open }) {
  return <article className="card">
    <button className="swatch" style={tint(item.colour)} onClick={() => open(item.article_id)} aria-label={"Voir " + item.name}>
      <span>{item.type}</span><small>{item.colour}</small>
    </button>
    <div className="card-body">
      <p className="category">{item.group}</p>
      <h3><button onClick={() => open(item.article_id)}>{item.name}</button></h3>
      {item.reasons && <details><summary>Pourquoi cet article&nbsp;?</summary>
        <ul>{item.reasons.map((reason, index) => <li key={index}>{reason.text}</li>)}</ul>
      </details>}
      <div className="feedback">
        <button type="button" aria-label={"J’aime " + item.name} aria-pressed={vote === 1}
          onClick={() => updateVote(item.article_id, vote === 1 ? 0 : 1)}>J’aime</button>
        <button type="button" aria-label={"Pas pour moi " + item.name} aria-pressed={vote === -1}
          onClick={() => updateVote(item.article_id, vote === -1 ? 0 : -1)}>Pas pour moi</button>
      </div>
    </div>
  </article>;
}

function ProductDialog({ id, open, close }) {
  const dialog = useRef(null);
  const { data, loading, error } = useRequest(id ? "/articles/" + id : null, null);
  useEffect(() => {
    if (id && !dialog.current.open) dialog.current.showModal();
    if (!id && dialog.current.open) dialog.current.close();
  }, [id]);
  return <dialog ref={dialog} onClose={close}>
    <button className="dialog-close" onClick={close}>Fermer</button>
    {error && <p role="alert">{error}</p>}
    {loading && <p>Chargement de l’article…</p>}
    {!loading && data && data.article.article_id === id && <>
      <p className="category">{data.article.type} · {data.article.colour}</p>
      <h2>{data.article.name}</h2>
      <p>{data.article.description || "Description indisponible."}</p>
      {!!data.similar.length && <>
        <h3>Articles similaires</h3>
        <ul className="similar">{data.similar.map(item => <li key={item.article_id}>
          <button className="plain" onClick={() => open(item.article_id)}>{item.name} · {item.colour}</button>
        </li>)}</ul>
      </>}
    </>}
  </dialog>;
}

function Results() {
  const [segment, setSegment] = useState("connus");
  const [period, setPeriod] = useState("test");
  const { data, error, loading } = useRequest("/report", null);
  if (error) return <p role="alert">{error}</p>;
  if (loading || !data) return <p>Chargement des résultats…</p>;
  const rows = data[period].filter(row => row.segment === segment);
  const format = value => (100*Number(value)).toLocaleString("fr-FR", { maximumFractionDigits: 2 }) + " %";
  return <section>
    <div className="section-heading"><div><h1>Résultats</h1><p>Modèle sélectionné sur la validation&nbsp;: {data.manifest.modele}</p></div></div>
    <div className="filters">
      <label>Période<select value={period} onChange={e => setPeriod(e.target.value)}>
        <option value="test">Test final</option><option value="validation">Validation</option>
      </select></label>
      <label>Segment<select value={segment} onChange={e => setSegment(e.target.value)}>
        <option value="connus">Profils connus</option><option value="nouveaux">Nouveaux profils</option>
        <option value="articles_sans_historique">Articles sans historique</option><option value="tous">Tous les profils</option>
      </select></label>
    </div>
    <p>{data.manifest[period].join(" au ")} · {rows[0]?.profils} profils dans ce segment</p>
    <div className="table-wrap"><table><thead><tr><th>Système</th><th>NDCG@12</th><th>Recall@12</th><th>Rappel candidats</th><th>Couverture</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.modele}><th scope="row">{row.modele}</th>
        <td>{format(row.ndcg12)}</td><td>{format(row.recall12)}</td>
        <td>{format(row.rappel_candidats)}</td><td>{format(row.couverture)}</td></tr>)}</tbody>
    </table></div>
  </section>;
}

function Preferences({ meta, prefs, save }) {
  const [draft, setDraft] = useState(prefs);
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => { setDraft(prefs); }, [prefs]);
  return <section>
    <div className="section-heading"><div><h1>Mes préférences</h1><p>Choisis jusqu’à quatre valeurs par critère.</p></div></div>
    <form className="preference-form" onSubmit={async event => {
      event.preventDefault();
      setSaving(true);
      try { setSaved(await save(draft)); } finally { setSaving(false); }
    }}>
      {attributes.map(([key, label]) => <fieldset key={key}>
        <legend>{label}</legend>
        <label className="sr-only" htmlFor={key}>Ajouter une valeur pour {label}</label>
        <select id={key} value="" disabled={(draft[key] || []).length >= 4}
          onChange={event => {
            setDraft({ ...draft, [key]: [...(draft[key] || []), event.target.value] });
            setSaved(false);
          }}>
          <option value="">Ajouter…</option>
          {(meta.filters?.[key] || []).filter(value => !(draft[key] || []).includes(value))
            .map(value => <option key={value}>{value}</option>)}
        </select>
        <div className="chips">{(draft[key] || []).map(value => <button className="chip" key={value}
          type="button" aria-label={"Retirer " + value} onClick={() => {
            setDraft({ ...draft, [key]: draft[key].filter(entry => entry !== value) });
            setSaved(false);
          }}>{value} ×</button>)}</div>
      </fieldset>)}
      <div><button className="solid" disabled={saving}>{saving ? "Enregistrement…" : "Enregistrer les préférences"}</button>
        {saved && <span role="status" className="saved">Préférences enregistrées.</span>}</div>
    </form>
  </section>;
}

function App() {
  const readPage = () => pages.some(([key]) => key === location.hash.slice(1)) ? location.hash.slice(1) : "pour-vous";
  const [page, setPage] = useState(readPage);
  useEffect(() => {
    const change = () => { setPage(readPage()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  const [profile, setProfile] = useState("profil-1");
  const [state, setState] = useState(initialState);
  const [revision, setRevision] = useState(0);
  const [mode, setMode] = useState("hybride");
  const [error, setError] = useState("");
  const [product, setProduct] = useState(null);
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("");
  const [colour, setColour] = useState("");
  const [offset, setOffset] = useState(0);
  const profilePath = "/profiles/" + profile;
  const metaRequest = useRequest("/meta", {});
  const meta = metaRequest.data;
  const profileRequest = useRequest(profilePath, initialState);
  useEffect(() => { setState(profileRequest.data); }, [profileRequest.data]);
  const recs = useRequest(page === "pour-vous" ? profilePath + "/recommendations?mode=" + mode + "&v=" + revision : null, {});
  const filters = new URLSearchParams({ q: query, group, colour, offset, limit: 24 });
  const catalogue = useRequest(page === "catalogue" ? "/catalogue?" + filters : null, {});
  const articles = page === "catalogue" ? catalogue : recs;

  async function updateVote(article, value) {
    setError("");
    try {
      await api(profilePath + "/feedback/" + article, { method: "PUT", body: JSON.stringify({ value }) });
      setState(previous => ({ ...previous, feedback: { ...previous.feedback, [article]: value } }));
      setRevision(previous => previous+1);
    } catch (err) { setError(err.message); }
  }

  async function save(preferences) {
    setError("");
    try {
      const next = await api(profilePath + "/preferences", { method: "PUT", body: JSON.stringify(preferences) });
      setState(previous => ({ ...previous, preferences: next.preferences }));
      setRevision(previous => previous+1);
      return true;
    } catch (err) { setError(err.message); return false; }
  }

  return <>
    <header><div className="header-inner">
      <a className="brand" href="#pour-vous">vestiaire<span>.</span></a>
      <nav aria-label="Navigation principale">{pages.map(([key, label]) =>
        <a key={key} href={"#" + key} aria-current={page === key ? "page" : undefined}>{label}</a>)}</nav>
      <label className="profile"><span>Profil</span><select value={profile}
        onChange={e => { setError(""); setState(initialState); setProfile(e.target.value); }}>
        {(meta.profiles || [{ id: "profil-1", label: "Profil historique 1" }]).map(p =>
          <option key={p.id} value={p.id}>{p.label}</option>)}
        <option value="nouveau">Nouveau profil</option>
      </select></label>
    </div></header>
    <main>
      {(error || metaRequest.error || profileRequest.error) && <p className="notice" role="alert">
        {error || metaRequest.error || profileRequest.error}</p>}
      {page === "resultats" && <Results />}
      {page === "preferences" && <Preferences key={profile} meta={meta} prefs={state.preferences} save={save} />}
      {page === "pour-vous" && <>
        <section className="hero">
          <div><p className="eyebrow">Sélection personnelle</p><h1>Votre vestiaire,<br />à votre façon.</h1>
          <a className="solid" href="#preferences">Choisir mes préférences</a></div>
          <div className="hero-art" aria-hidden="true"><i></i><i></i><i></i></div>
        </section>
        <div className="section-heading"><div><h2>Pour vous</h2>
          <p>{recs.data.fallback ? "Sélection basée sur les achats récents." :
            (recs.data.model ? "Recommandations personnalisées · " + recs.data.model : "Recommandations personnalisées")}</p></div>
          <label>Classement<select value={mode} onChange={e => setMode(e.target.value)}>
            <option value="hybride">Hybride explicable</option><option value="neuronal">Modèle neuronal</option>
            <option value="validation">Configuration validée</option><option value="popularite">Popularité récente</option>
          </select></label>
        </div>
      </>}
      {page === "catalogue" && <>
        <div className="section-heading"><div><h1>Catalogue</h1><p>{catalogue.data.total?.toLocaleString("fr-FR")} articles</p></div></div>
        <form className="filters" onSubmit={e => { e.preventDefault(); setOffset(0); setQuery(q.trim()); }}>
          <label>Recherche<input value={q} onChange={e => setQ(e.target.value)} placeholder="Nom, type ou couleur" /></label>
          <label>Famille<select value={group} onChange={e => { setGroup(e.target.value); setOffset(0); }}>
            <option value="">Toutes</option>{meta.filters?.group.map(value => <option key={value}>{value}</option>)}</select></label>
          <label>Couleur<select value={colour} onChange={e => { setColour(e.target.value); setOffset(0); }}>
            <option value="">Toutes</option>{meta.filters?.colour.map(value => <option key={value}>{value}</option>)}</select></label>
          <button className="solid">Rechercher</button>
        </form>
      </>}
      {["catalogue", "pour-vous"].includes(page) && <>
        {articles.error && <p role="alert" className="notice">{articles.error}</p>}
        {articles.loading ? <p role="status">Chargement…</p> : <>
          {!articles.data.items?.length && !articles.error && <p>Aucun article à afficher.</p>}
          <div className="grid">{articles.data.items?.map(item => <Card key={item.article_id} item={item}
            vote={state.feedback[item.article_id]} updateVote={updateVote} open={setProduct} />)}</div>
        </>}
        {page === "catalogue" && <div className="pagination"><button disabled={!offset}
          onClick={() => setOffset(Math.max(0, offset-24))}>Précédent</button>
          <span>Page {Math.floor(offset/24)+1}</span><button disabled={offset+24 >= (catalogue.data.total || 0)}
          onClick={() => setOffset(offset+24)}>Suivant</button></div>}
      </>}
    </main>
    <footer>Vestiaire · Projet multidisciplinaire · ENSA Khouribga</footer>
    <ProductDialog id={product} open={setProduct} close={() => setProduct(null)} />
  </>;
}

createRoot(document.getElementById("root")).render(<App />);
