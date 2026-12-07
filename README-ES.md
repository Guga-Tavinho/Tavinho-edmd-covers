<p align="right">
  <a href="./README.md">Português</a> |
  <a href="./README-EN.md">English</a> |
  <strong>Español</strong>
</p>

# Firmware de carátulas para EverDrive-MD V2

Firmware para el EverDrive-MD V2 que muestra la **carátula del juego en el explorador de archivos**. Al pasar el cursor sobre una ROM, la carátula aparece al lado de la lista, como en los menús de flashcarts modernos.

Incluye **EDMD Cover Tools**, un programa para Windows que instala la firmware en la tarjeta SD y añade las carátulas de tus juegos.

<h2 align="center">🎥 Demostración en vídeo</h2>

<p align="center">
  <a href="https://www.youtube.com/watch?v=ZBZwvmXG3as&t=1s">
    <img
      src="https://i.imgur.com/IX8iTHN.jpeg"
      alt="Ver la demostración en vídeo"
      width="700"
    >
  </a>
</p>

<p align="center">
  Haz clic en la imagen para verlo en YouTube.
</p>

## Qué necesitas

- Un EverDrive-MD V2 con tarjeta SD.
- Un PC con Windows 10 u 11 (64 bits) e internet.

## Descarga

- **EDMD Cover Tools:** descarga [`EDMD-Cover-Tools.exe`](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/releases/tag/Cover-Tools-2.0). No necesita instalación, solo ábrelo.
- **Firmware:** EDMD Cover Tools la descarga e instala por ti. Si prefieres hacerlo a mano, está en las [releases](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/releases), en portugués (`COVERS-PTBR.BIN`), inglés (`COVERS-EN.BIN`) y español (`COVERS-ES.BIN`).

Como el `.exe` no está firmado, Windows puede mostrar el aviso de SmartScreen. Haz clic en **Más información → Ejecutar de todas formas**.

## Cómo usarla

### 1. Instalar la firmware

1. Pon la tarjeta SD del EverDrive en el PC y abre **EDMD Cover Tools**. Encuentra la tarjeta solo; si no la encuentra, elígela arriba en la ventana.
2. En **Instalar firmware**, elige el idioma y haz clic en **Instalar en la tarjeta**. El `.BIN` se copia a la raíz de la SD.
3. Pon la SD en el EverDrive, abre el menú **OS Update** y elige el archivo `.BIN`.

Solo hace falta hacerlo una vez. Para añadir o cambiar carátulas después, no hay que actualizar la firmware de nuevo.

### 2. Poner las carátulas

1. En **Mis juegos** aparecen los juegos de la tarjeta y cuáles ya tienen carátula.
2. Para conseguir las carátulas, usa una de estas opciones:
   - **Buscar carátulas en línea:** descarga las carátulas de la carpeta [`covers-pack`](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/tree/main/covers-pack), con más de 800 juegos.
   - **Buscar carátulas localmente:** usa imágenes de una carpeta de tu ordenador, por el nombre del juego.
   - **Elegir carátula…:** elige la carátula de un solo juego. En **Ajustar recorte…** puedes cambiar el encuadre.
3. En **Generar .PAK**, haz clic en **Generar .PAK**. Las carátulas se graban en la tarjeta.
4. Pon la SD en el EverDrive y abre el explorador de archivos.

La vista previa muestra cómo quedará la carátula en el EverDrive antes de grabarla.

## Conviene saber

- Las carátulas se muestran para ROMs `.bin`.
- Las carátulas se guardan en `0.PAK` y de `A.PAK` a `Z.PAK` en la raíz de la SD, separadas por la primera letra del nombre del juego (`0.PAK` es para nombres que empiezan por número).
- Cada `.PAK` guarda hasta **150 carátulas**, hasta **4050 carátulas** en total.
- En pantalla, la carátula tiene 128x160 píxeles y 16 colores. El programa la convierte desde PNG o JPG.
- La firmware también corrige el cambio de página del explorador: al avanzar o retroceder de página, el cursor va al primer juego de la página.
- EDMD Cover Tools también puede grabar la carátula de un solo juego, borrar todas las carátulas de la tarjeta (con copia de seguridad) y exportar la lista de juegos sin carátula.
- La firmware no modifica el área de recuperación del EverDrive. Si la consola no arranca después de la actualización, enciéndela manteniendo **A+B+C** para volver a la firmware de recuperación.

# Créditos

Firmware de carátulas y herramienta por: Tavinho Games

Sígueme en Instagram: **[@tavinho.games](https://instagram.com/tavinho.games)**  
Suscríbete al canal: **[youtube.com/@tavinho-games](https://youtube.com/@tavinho-games)**
