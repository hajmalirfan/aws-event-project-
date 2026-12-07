const express = require('express');
const mysql = require('mysql2/promise');

const app = express();
app.use(express.json());

const pool = mysql.createPool({
    host: 'localhost',
    user: 'root',
    password: '4353',
    database: 'aws_event_db',
    waitForConnections: true,
    connectionLimit: 10,
    queueLimit: 0
});

const resources = {
    employees: {
        table: 'employee',
        pk: 'employee_id',
        fields: ['first_name', 'last_name', 'email', 'phone', 'position', 'salary', 'hire_date', 'is_active'],
        required: ['first_name', 'last_name', 'email']
    },
    products: {
        table: 'product',
        pk: 'product_id',
        fields: ['name', 'description', 'category', 'price', 'stock_qty', 'is_active'],
        required: ['name', 'price']
    },
    orders: {
        table: '`order`',
        pk: 'order_id',
        fields: ['employee_id', 'product_id', 'customer_name', 'customer_email', 'quantity', 'unit_price', 'total_amount', 'status', 'order_date'],
        required: ['customer_name', 'quantity', 'unit_price']
    },
    payments: {
        table: 'payment',
        pk: 'payment_id',
        fields: ['order_id', 'amount', 'method', 'status', 'transaction_ref', 'paid_at'],
        required: ['order_id', 'amount']
    }
};

function handleError(err, res) {
    if (err.code === 'ER_DUP_ENTRY') {
        return res.status(409).json({ error: 'Duplicate entry' });
    }
    if (err.code === 'ER_NO_REFERENCED_ROW_2' || err.code === 'ER_ROW_IS_REFERENCED_2') {
        return res.status(400).json({ error: 'Invalid or referenced foreign key' });
    }
    console.error(err);
    res.status(500).json({ error: err.message });
}

function route(handler) {
    return async (req, res) => {
        try {
            await handler(req, res);
        } catch (err) {
            handleError(err, res);
        }
    };
}

function pickFields(config, body) {
    const data = {};
    for (const field of config.fields) {
        if (body[field] !== undefined) data[field] = body[field];
    }
    return data;
}

function missingRequired(config, data) {
    return config.required.find(
        (field) => data[field] === undefined || data[field] === null || data[field] === ''
    );
}

app.get('/', (req, res) => {
    res.json({ message: 'AWS Event Project API is running', database: 'aws_event_db' });
});

app.get('/health', route(async (req, res) => {
    await pool.query('SELECT 1');
    res.json({ status: 'ok', database: 'aws_event_db' });
}));

for (const [name, config] of Object.entries(resources)) {
    const { table, pk } = config;

    // GET all
    app.get(`/api/${name}`, route(async (req, res) => {
        const limit = Math.min(Math.max(parseInt(req.query.limit, 10) || 100, 1), 500);
        const skip = Math.max(parseInt(req.query.skip, 10) || 0, 0);
        let sql = `SELECT * FROM ${table}`;
        const params = [];

        if (name === 'orders' && req.query.status) {
            sql += ' WHERE status = ?';
            params.push(req.query.status);
        }

        sql += ` ORDER BY ${pk} LIMIT ? OFFSET ?`;
        params.push(limit, skip);

        const [rows] = await pool.query(sql, params);
        res.json(rows);
    }));

    // GET by id
    app.get(`/api/${name}/:id`, route(async (req, res) => {
        const [rows] = await pool.query(`SELECT * FROM ${table} WHERE ${pk} = ?`, [req.params.id]);
        if (rows.length === 0) {
            return res.status(404).json({ error: `${name.slice(0, -1)} not found` });
        }
        res.json(rows[0]);
    }));

    // POST create
    app.post(`/api/${name}`, route(async (req, res) => {
        const data = pickFields(config, req.body);
        const missing = missingRequired(config, data);
        if (missing) {
            return res.status(400).json({ error: `Missing required field: ${missing}` });
        }

        if (name === 'orders' && data.total_amount === undefined) {
            data.total_amount = Number(data.quantity) * Number(data.unit_price);
        }

        const keys = Object.keys(data);
        const sql = `INSERT INTO ${table} (${keys.join(', ')}) VALUES (${keys.map(() => '?').join(', ')})`;
        const [result] = await pool.query(sql, keys.map((key) => data[key]));

        const [rows] = await pool.query(`SELECT * FROM ${table} WHERE ${pk} = ?`, [result.insertId]);
        res.status(201).json(rows[0]);
    }));

    // PUT update
    app.put(`/api/${name}/:id`, route(async (req, res) => {
        const data = pickFields(config, req.body);
        delete data[pk];

        if (name === 'orders' && data.total_amount === undefined &&
            (data.quantity !== undefined || data.unit_price !== undefined)) {
            const [current] = await pool.query(
                `SELECT quantity, unit_price FROM ${table} WHERE ${pk} = ?`,
                [req.params.id]
            );
            if (current.length === 0) {
                return res.status(404).json({ error: 'order not found' });
            }
            const quantity = data.quantity ?? current[0].quantity;
            const unitPrice = data.unit_price ?? current[0].unit_price;
            data.total_amount = Number(quantity) * Number(unitPrice);
        }

        const keys = Object.keys(data);
        if (keys.length === 0) {
            return res.status(400).json({ error: 'No fields to update' });
        }

        const sql = `UPDATE ${table} SET ${keys.map((key) => `${key} = ?`).join(', ')} WHERE ${pk} = ?`;
        const [result] = await pool.query(sql, [...keys.map((key) => data[key]), req.params.id]);

        if (result.affectedRows === 0) {
            return res.status(404).json({ error: `${name.slice(0, -1)} not found` });
        }

        const [rows] = await pool.query(`SELECT * FROM ${table} WHERE ${pk} = ?`, [req.params.id]);
        res.json(rows[0]);
    }));

    // DELETE
    app.delete(`/api/${name}/:id`, route(async (req, res) => {
        const [result] = await pool.query(`DELETE FROM ${table} WHERE ${pk} = ?`, [req.params.id]);
        if (result.affectedRows === 0) {
            return res.status(404).json({ error: `${name.slice(0, -1)} not found` });
        }
        res.json({ message: `${name.slice(0, -1)} deleted successfully` });
    }));
}

pool.getConnection()
    .then((connection) => {
        console.log('MySQL Connected Successfully! (aws_event_db)');
        connection.release();
    })
    .catch((err) => {
        console.log('Database Connection Failed:', err.message);
    });

app.listen(3000, () => {
    console.log('AWS Event REST API running on port 3000');
});
