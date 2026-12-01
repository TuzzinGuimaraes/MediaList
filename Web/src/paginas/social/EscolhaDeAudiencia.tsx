// Quem vê a Lista: Público e Privado lado a lado, cada um com a explicação da audiência.
import { AUDIENCIAS, TEXTOS_SOCIAIS, type Visibilidade } from '@dominio/social';

export function EscolhaDeAudiencia({ valor, aoEscolher }: { valor: Visibilidade; aoEscolher(v: Visibilidade): void }) {
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1.5 text-[13px] font-semibold text-texto-suave">{TEXTOS_SOCIAIS.audiencia}</legend>
      {AUDIENCIAS.map((a) => (
        <label
          key={a.valor}
          className={`flex cursor-pointer gap-3 rounded-md border p-3 has-focus-visible:ring-2 has-focus-visible:ring-marca-texto ${
            valor === a.valor ? 'border-marca-texto bg-superficie-alta' : 'border-borda'
          }`}
        >
          <input
            type="radio"
            name="visibilidade"
            value={a.valor}
            checked={valor === a.valor}
            onChange={() => aoEscolher(a.valor)}
            aria-describedby={`audiencia-${a.valor}`}
            className="mt-1 accent-marca"
          />
          <span className="flex flex-col gap-0.5">
            <span className="font-semibold text-texto-forte">{a.titulo}</span>
            <span id={`audiencia-${a.valor}`} className="text-[13px] text-texto-suave">
              {a.descricao}
            </span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}
