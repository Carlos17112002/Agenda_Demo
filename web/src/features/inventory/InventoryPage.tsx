import { useState } from 'react';

import { useAuth } from '../../auth/AuthProvider';
import { EmptyState } from '../../components/ui/EmptyState';
import { PageHeader } from '../../components/ui/PageHeader';
import { InventoryBatchesTab } from './InventoryBatchesTab';
import { InventoryCatalogTab } from './InventoryCatalogTab';
import { InventoryFilesTab } from './InventoryFilesTab';
import { InventoryObjectsTab } from './InventoryObjectsTab';
import { InventoryRotationTab } from './InventoryRotationTab';
import { InventoryPurchasesTab } from './InventoryPurchasesTab';
import { InventoryStockTab } from './InventoryStockTab';
import { InventoryTransfersTab } from './InventoryTransfersTab';

const TABS = [
  { value: 'catalog', label: 'Catálogo' },
  { value: 'stock', label: 'Existencias' },
  { value: 'rotation', label: 'Rotación y valorización' },
  { value: 'purchases', label: 'Compras' },
  { value: 'transfers', label: 'Traspasos' },
  { value: 'batches', label: 'Lotes' },
  { value: 'objects', label: 'Objetos' },
  { value: 'files', label: 'Archivos' },
] as const;

type TabValue = (typeof TABS)[number]['value'];

export function InventoryPage() {
  const { can } = useAuth();
  const [tab, setTab] = useState<TabValue>('catalog');

  if (!can('inventory.read')) {
    return (
      <EmptyState
        title="Sin acceso a inventario"
        description="Tu rol no tiene permiso para consultar el inventario de la empresa."
      />
    );
  }

  return (
    <section>
      <PageHeader
        title="Inventario"
        description="Catálogo con variantes y precios con IVA, existencias por bodega, compras a proveedores, traspasos entre bodegas, lotes con vencimientos, series, objetos y archivos."
      />

      <div role="tablist" aria-label="Inventario" className="mb-4 flex flex-wrap gap-2 border-b border-line">
        {TABS.map((item) => (
          <button
            key={item.value}
            type="button"
            role="tab"
            id={`inventory-tab-${item.value}`}
            aria-selected={tab === item.value}
            aria-controls={`inventory-panel-${item.value}`}
            tabIndex={tab === item.value ? 0 : -1}
            onClick={() => setTab(item.value)}
            onKeyDown={(event) => {
              if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
              event.preventDefault();
              const index = TABS.findIndex((entry) => entry.value === tab);
              const nextIndex =
                event.key === 'ArrowRight'
                  ? (index + 1) % TABS.length
                  : (index - 1 + TABS.length) % TABS.length;
              const next = TABS[nextIndex];
              setTab(next.value);
              window.document.getElementById(`inventory-tab-${next.value}`)?.focus();
            }}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand ${
              tab === item.value
                ? 'border-brand text-ink'
                : 'border-transparent text-muted hover:text-ink'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'catalog' ? (
        <section
          role="tabpanel"
          id="inventory-panel-catalog"
          aria-labelledby="inventory-tab-catalog"
        >
          <InventoryCatalogTab />
        </section>
      ) : null}
      {tab === 'stock' ? (
        <section
          role="tabpanel"
          id="inventory-panel-stock"
          aria-labelledby="inventory-tab-stock"
        >
          <InventoryStockTab />
        </section>
      ) : null}
      {tab === 'rotation' ? (
        <section role="tabpanel" id="inventory-panel-rotation" aria-labelledby="inventory-tab-rotation">
          <InventoryRotationTab />
        </section>
      ) : null}
      {tab === 'purchases' ? (
        <section
          role="tabpanel"
          id="inventory-panel-purchases"
          aria-labelledby="inventory-tab-purchases"
        >
          <InventoryPurchasesTab />
        </section>
      ) : null}
      {tab === 'transfers' ? (
        <section
          role="tabpanel"
          id="inventory-panel-transfers"
          aria-labelledby="inventory-tab-transfers"
        >
          <InventoryTransfersTab />
        </section>
      ) : null}
      {tab === 'batches' ? (
        <section
          role="tabpanel"
          id="inventory-panel-batches"
          aria-labelledby="inventory-tab-batches"
        >
          <InventoryBatchesTab />
        </section>
      ) : null}
      {tab === 'objects' ? (
        <section
          role="tabpanel"
          id="inventory-panel-objects"
          aria-labelledby="inventory-tab-objects"
        >
          <InventoryObjectsTab />
        </section>
      ) : null}
      {tab === 'files' ? (
        <section
          role="tabpanel"
          id="inventory-panel-files"
          aria-labelledby="inventory-tab-files"
        >
          <InventoryFilesTab />
        </section>
      ) : null}
    </section>
  );
}
