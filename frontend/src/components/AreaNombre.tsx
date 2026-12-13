import { useLayoutEffect, useRef, type TextareaHTMLAttributes } from 'react';

/** Campo de texto que crece en alto para que el nombre se lea completo. Enter no agrega líneas: confirma. */
export function AreaNombre(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const t = ref.current;
    if (!t) return;
    const ajustar = () => { t.style.height = 'auto'; t.style.height = `${t.scrollHeight + 2}px`; };
    ajustar();
    let ancho = t.clientWidth;
    const o = new ResizeObserver(() => { if (t.clientWidth !== ancho) { ancho = t.clientWidth; ajustar(); } });
    o.observe(t);
    return () => o.disconnect();
  }, [props.value]);
  return (
    <textarea {...props} ref={ref} rows={1}
      onKeyDown={(e) => {
        if (e.key !== 'Enter') return;
        e.preventDefault();
        const form = e.currentTarget.form;
        if (form) form.requestSubmit(); else e.currentTarget.blur();
      }} />
  );
}
