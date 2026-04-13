# Shipment Risk Agent upgrade notes

This package includes:
- Backend shipment creation endpoint (`POST /shipments`)
- Frontend shipment entry page for sea, road, and air
- Branding updates to `Shipment Risk Agent`
- Dashboard polish and navigation updates

## Run

### Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```
