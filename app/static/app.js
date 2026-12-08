(() => {
  const format = (milliseconds) => {
    const minutes = Math.max(0, Math.floor(Math.abs(milliseconds) / 60000));
    const hours = Math.floor(minutes / 60);
    const days = Math.floor(hours / 24);
    if (days) return `${days}d ${hours % 24}h`;
    if (hours) return `${hours}h ${minutes % 60}m`;
    return `${minutes}m`;
  };
  const update = () => {
    document.querySelectorAll('[data-countdown]').forEach((element) => {
      const due = Date.parse(element.dataset.countdown);
      if (!Number.isFinite(due)) return;
      const delta = due - Date.now();
      element.textContent = delta < 0 ? `Overdue ${format(delta)}` : `${format(delta)} left`;
      element.classList.toggle('urgent-text', delta < 0);
    });
  };
  update();
  window.setInterval(update, 30000);
})();

