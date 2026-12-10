---
name: GeoFlood-AI
description: Servicio público claro para que cada vecino de Esmeraldas encuentre su barrio en el mapa.
colors:
  plano: "#0F766E"
  plano-700: "#0B5F59"
  plano-50: "#E6F4F2"
  menta: "#5EEAD4"
  ink: "#0B1F33"
  muted: "#46586C"
  paper: "#FFFFFF"
  wash: "#F3F6F9"
  line: "#DCE3EB"
  rule: "#8796A9"
  warn: "#FCD97A"
  mark: "#C53B2C"
  mark-50: "#FDEEEB"
typography:
  display:
    fontFamily: "Atkinson Hyperlegible Next, system-ui, sans-serif"
    fontSize: "3.5rem"
    fontWeight: 800
    lineHeight: 1.05
  headline:
    fontFamily: "Atkinson Hyperlegible Next, system-ui, sans-serif"
    fontSize: "2.5rem"
    fontWeight: 800
    lineHeight: 1.25
  body:
    fontFamily: "Atkinson Hyperlegible Next, system-ui, sans-serif"
    fontSize: "1.0625rem"
    lineHeight: 1.5
  data:
    fontFamily: "Atkinson Hyperlegible Mono, ui-monospace, monospace"
rounded:
  lg: "8px"
  xl: "12px"
  2xl: "16px"
  3xl: "24px"
  full: "9999px"
components:
  button-primary:
    backgroundColor: "{colors.plano}"
    textColor: "{colors.paper}"
    rounded: "{rounded.xl}"
    height: "48px"
  button-primary-hover:
    backgroundColor: "{colors.plano-700}"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.xl}"
    height: "48px"
---

# Design System: GeoFlood-AI

## Overview

**Creative North Star: "Agua clara"**

Un servicio público ordenado y fácil: fondo claro, tinta marina, verde azulado para actuar y la susceptibilidad en cinco azules. La portada y el panel comparten colores, logo, botones y superficies.

- Sin fotos (pedido del usuario). La única imagen es el mapa de la portada, dibujado con datos reales.
- Esquinas redondeadas y sombra suave.

## Colors

- **Verde azulado** (`plano`): acción principal, enlaces y estado activo.
- **Menta** (`menta`): estado activo e iconos sobre tinta.
- **Tinta marina** (`ink`): texto, menú del panel, pie.
- **Gris azulado** (`wash`, `line`, `rule`): fondos, divisiones y bordes de campos.
- **Coral** (`mark`): ECU 911 y errores.
- **Amarillo** (`warn`): advertencias dentro del panel.

**La regla del color con significado.** El verde se toca, el coral es urgencia o error, los cinco azules son dato.

## Typography

Atkinson Hyperlegible Next, autoalojada; Mono para direcciones y código. Títulos en peso 800. Campos de 16 px como mínimo. Sin antetítulos.

## Layout

Portada: titular y botones a la izquierda, mapa a la derecha (en teléfono, apilados y con botón fijo abajo al bajar). Visor: columna de consulta y mapa fijo. Panel: menú de los seis módulos sobre tinta (17rem) y contenido de hasta 64rem; en teléfono, menú «Módulos». Acceso: franja de tinta y formulario en dos columnas. Sin desplazamiento horizontal.

## Elevation & Depth

Dos sombras: `suave` para botones, paneles y controles del mapa; `elevada` para el mapa de la portada.

## Shapes

Radio de 8px en campos, 12px en botones, 16px en paneles y mapa, 24px en el mapa y las tarjetas grandes de la portada. Etiquetas en píldora.

## Components

- **Botones:** 48px de alto; primario verde azulado, secundario con borde.
- **Panel:** tarjeta blanca sobre `wash`.
- **Menú de módulos:** icono por módulo; la página actual en píldora menta.
- **Escala de niveles:** cinco bloques de color con nombre, número y significado.
- **Lectura del punto:** nivel grande, escala de cinco pasos y una frase.
- **Foco:** contorno de 3px verde azulado (menta sobre fondos oscuros).

## Do's and Don'ts

- **Do** rehacer el mapa de la portada si cambia el mapa publicado.
- **Do** mantener «© OpenStreetMap» en una esquina del mapa (lo exige su licencia).
- **Do** acompañar cada color de clase con su nombre y número.
- **Do** decir «Dato preliminar» junto al nivel de un punto cuando el modelo no está aceptado.
- **Don't** añadir fotos.
- **Don't** presentar la susceptibilidad como alerta o pronóstico.
- **Don't** abrir la portada ni el mapa con recuadros de advertencia; los límites van en la lectura del punto, las preguntas y la sección de fiabilidad.
