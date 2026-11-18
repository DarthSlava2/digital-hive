export default function Home() {
  return (
    <div className="workspace">
      <header className="page-heading">
        <div>
          <p className="eyebrow">ПАСЕКА / ОБЗОР</p>
          <h1>Мониторинг</h1>
        </div>
        <span className="workspace-tag">Рабочее пространство</span>
      </header>

      <section className="welcome-panel" aria-labelledby="welcome-title">
        <div className="welcome-mark" aria-hidden="true">У</div>
        <div className="welcome-copy">
          <p className="section-kicker">ЦИФРОВОЙ УЛЕЙ</p>
          <h2 id="welcome-title">Рабочая область готова</h2>
          <p>Здесь появится обзор пасеки, когда будут подключены данные.</p>
        </div>
        <span className="connection-state"><span className="state-dot" /> Нет подключённых данных</span>
      </section>

      <div className="section-divider" />
      <p className="quiet-note">Показатели, тревоги и события появятся после подключения источника данных.</p>
    </div>
  );
}
