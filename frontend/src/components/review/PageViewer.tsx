import { ChevronLeft, ChevronRight, Maximize2, ZoomIn, ZoomOut } from 'lucide-react'
import { TransformComponent, TransformWrapper } from 'react-zoom-pan-pinch'
import { secondaryButtonClass } from '../ui'

export interface Box {
  path: string
  page: number
  bbox: [number, number, number, number]
}

interface Props {
  documentId: string
  pages: { number: number; width: number; height: number }[]
  page: number
  onPageChange: (page: number) => void
  boxes: Box[]
  selectedPath: string | null
  onSelect: (path: string) => void
}

// Page image rendered by the backend, with evidence boxes positioned in % of the page size,
// so they stay aligned at any zoom level.
export default function PageViewer({ documentId, pages, page, onPageChange, boxes, selectedPath, onSelect }: Props) {
  const current = pages.find((p) => p.number === page)
  return (
    <div className="flex h-full flex-col">
      <TransformWrapper minScale={0.5} maxScale={5} limitToBounds={false}>
        {({ zoomIn, zoomOut, resetTransform }) => (
          <>
            <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
              <div className="flex items-center gap-2 text-sm">
                <button type="button" className={secondaryButtonClass} disabled={page <= 1} onClick={() => onPageChange(page - 1)} aria-label="Previous page">
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <span className="tabular-nums text-slate-600">Page {page} of {pages.length || 1}</span>
                <button type="button" className={secondaryButtonClass} disabled={page >= pages.length} onClick={() => onPageChange(page + 1)} aria-label="Next page">
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
              <div className="flex gap-1">
                <button type="button" className={secondaryButtonClass} onClick={() => zoomOut()} aria-label="Zoom out"><ZoomOut className="h-4 w-4" /></button>
                <button type="button" className={secondaryButtonClass} onClick={() => zoomIn()} aria-label="Zoom in"><ZoomIn className="h-4 w-4" /></button>
                <button type="button" className={secondaryButtonClass} onClick={() => resetTransform()} aria-label="Fit"><Maximize2 className="h-4 w-4" /></button>
              </div>
            </div>
            <div className="min-h-0 flex-1 overflow-hidden bg-slate-100">
              <TransformComponent wrapperStyle={{ width: '100%', height: '100%' }} contentStyle={{ width: '100%' }}>
                <div className="relative mx-auto w-full max-w-3xl bg-white shadow-sm">
                  <img src={`/api/documents/${documentId}/pages/${page}.png`} alt={`Page ${page}`} className="block w-full select-none" draggable={false} />
                  {current && boxes.filter((b) => b.page === page).map((b) => {
                    const selected = b.path === selectedPath
                    return (
                      <button
                        type="button"
                        key={b.path}
                        title={b.path}
                        onClick={() => onSelect(b.path)}
                        className={`absolute rounded-sm border ${selected ? 'z-10 border-2 border-sky-600 bg-sky-400/20' : 'border-amber-400/70 bg-amber-200/10 hover:bg-amber-200/30'}`}
                        style={{
                          left: `${(b.bbox[0] / current.width) * 100}%`,
                          top: `${(b.bbox[1] / current.height) * 100}%`,
                          width: `${((b.bbox[2] - b.bbox[0]) / current.width) * 100}%`,
                          height: `${((b.bbox[3] - b.bbox[1]) / current.height) * 100}%`,
                        }}
                      />
                    )
                  })}
                </div>
              </TransformComponent>
            </div>
          </>
        )}
      </TransformWrapper>
    </div>
  )
}
