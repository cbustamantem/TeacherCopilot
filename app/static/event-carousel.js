'use strict';
window.EventCarousel = class {
  constructor(target, renderCard) {
    this.target = target; this.renderCard = renderCard; this.events = []; this.index = 0;
  }
  update(events) {
    const selected = this.events[this.index]?.id;
    const oldLast = this.events.at(-1)?.id;
    this.events = events;
    if (events.at(-1)?.id !== oldLast) this.index = Math.max(0, events.length-1);
    else this.index = Math.max(0, events.findIndex(e => e.id === selected));
    this.draw();
  }
  move(delta) {
    this.index = Math.max(0, Math.min(this.events.length-1, this.index+delta));
    this.draw(delta);
  }
  draw(direction = 0) {
    this.target.replaceChildren();
    if (!this.events.length) {
      const text = document.createElement('p'); text.textContent = 'Los eventos generados aparecerán aquí.';
      this.target.append(text); return;
    }
    const nav = document.createElement('div'); nav.className = 'event-navigation';
    const previous = document.createElement('button'); previous.textContent = '← Anterior'; previous.className = 'secondary'; previous.disabled = this.index === 0;
    const next = document.createElement('button'); next.textContent = 'Siguiente →'; next.className = 'secondary'; next.disabled = this.index === this.events.length-1;
    const position = document.createElement('span'); position.setAttribute('aria-live', 'polite'); position.textContent = `Evento ${this.index+1} de ${this.events.length}`;
    previous.onclick = () => this.move(-1); next.onclick = () => this.move(1);
    nav.append(previous, position, next);
    const viewport = document.createElement('div'); viewport.className = 'event-viewport'; viewport.tabIndex = 0;
    viewport.setAttribute('role', 'region'); viewport.setAttribute('aria-label', 'Eventos de la clase. Usá las flechas izquierda y derecha para navegar.');
    viewport.onkeydown = e => {
      if (e.target !== viewport) return;
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); this.move(e.key === 'ArrowLeft' ? -1 : 1); this.target.querySelector('.event-viewport')?.focus(); }
    };
    const card = this.renderCard(this.events[this.index]);
    card.className += direction < 0 ? ' slide-from-left' : direction > 0 ? ' slide-from-right' : '';
    viewport.append(card); this.target.append(nav, viewport);
  }
};
