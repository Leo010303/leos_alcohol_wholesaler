from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from datetime import datetime
import socket
import platform

app = Flask(__name__)
app.config['SECRET_KEY'] = 'leos-alcohol-wholesaler-secret-key-2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///leos_alcohol.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Database Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    address = db.Column(db.Text, nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(50), nullable=False)
    in_stock = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending, paid, delivered, cancelled
    payment_method = db.Column(db.String(20), default='ecocash')
    delivery_address = db.Column(db.Text)
    customer_phone = db.Column(db.String(20))
    customer_name = db.Column(db.String(100))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', backref=db.backref('orders', lazy=True))

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    product_name = db.Column(db.String(100), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
    
    order = db.relationship('Order', backref=db.backref('items', lazy=True))
    product = db.relationship('Product')

class EcoCashPayment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    ecocash_number = db.Column(db.String(20), nullable=False)
    ecocash_reference = db.Column(db.String(100))
    status = db.Column(db.String(20), default='pending')  # pending, submitted, verified, failed
    submitted_at = db.Column(db.DateTime)
    verified_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    order = db.relationship('Order', backref=db.backref('payments', lazy=True))

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Main Routes
@app.route('/')
def index():
    products = Product.query.filter_by(in_stock=True).all()
    return render_template('index.html', products=products)

@app.route('/products')
def products():
    category = request.args.get('category', 'all')
    if category == 'all':
        products = Product.query.filter_by(in_stock=True).all()
    else:
        products = Product.query.filter_by(category=category, in_stock=True).all()
    return render_template('products.html', products=products, category=category)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        phone = request.form.get('phone')
        address = request.form.get('address')
        
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash('Username already exists!', 'error')
            return render_template('register.html')
        
        user = User(username=username, email=email, password=password, 
                   phone=phone, address=address)
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username, password=password).first()
        if user:
            login_user(user)
            if user.is_admin:
                return redirect(url_for('admin_dashboard'))
            else:
                return redirect(url_for('index'))
        else:
            flash('Invalid username or password', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('index'))

# Shopping Cart Routes
@app.route('/add_to_cart/<int:product_id>')
@login_required
def add_to_cart(product_id):
    product = Product.query.get_or_404(product_id)
    
    # Initialize cart in session if not exists
    if 'cart' not in session:
        session['cart'] = {}
    
    cart = session['cart']
    product_id_str = str(product_id)
    
    if product_id_str in cart:
        cart[product_id_str] += 1
    else:
        cart[product_id_str] = 1
    
    session['cart'] = cart
    flash(f'{product.name} added to cart!', 'success')
    return redirect(url_for('products'))

@app.route('/cart')
@login_required
def cart():
    cart_items = []
    total_amount = 0
    
    if 'cart' in session:
        for product_id, quantity in session['cart'].items():
            product = Product.query.get(int(product_id))
            if product:
                item_total = product.price * quantity
                cart_items.append({
                    'product': product,
                    'quantity': quantity,
                    'item_total': item_total
                })
                total_amount += item_total
    
    return render_template('cart.html', cart_items=cart_items, total_amount=total_amount)

@app.route('/update_cart/<int:product_id>', methods=['POST'])
@login_required
def update_cart(product_id):
    if 'cart' in session:
        cart = session['cart']
        product_id_str = str(product_id)
        action = request.form.get('action')
        
        if action == 'increase':
            cart[product_id_str] += 1
        elif action == 'decrease' and cart[product_id_str] > 1:
            cart[product_id_str] -= 1
        elif action == 'remove':
            del cart[product_id_str]
        
        session['cart'] = cart
    
    return redirect(url_for('cart'))

@app.route('/clear_cart')
@login_required
def clear_cart():
    session.pop('cart', None)
    flash('Cart cleared!', 'info')
    return redirect(url_for('cart'))

# Order and Payment Routes
@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    if 'cart' not in session or not session['cart']:
        flash('Your cart is empty!', 'error')
        return redirect(url_for('products'))
    
    # Calculate total
    total_amount = 0
    cart_items = []
    
    for product_id, quantity in session['cart'].items():
        product = Product.query.get(int(product_id))
        if product:
            item_total = product.price * quantity
            cart_items.append({
                'product': product,
                'quantity': quantity,
                'item_total': item_total
            })
            total_amount += item_total
    
    if request.method == 'POST':
        delivery_address = request.form.get('delivery_address')
        customer_phone = request.form.get('customer_phone')
        ecocash_number = request.form.get('ecocash_number')
        customer_name = request.form.get('customer_name')
        notes = request.form.get('notes', '')
        
        # Create order
        order = Order(
            user_id=current_user.id,
            total_amount=total_amount,
            delivery_address=delivery_address,
            customer_phone=customer_phone,
            customer_name=customer_name,
            notes=notes,
            payment_method='ecocash',
            status='pending'
        )
        db.session.add(order)
        db.session.flush()  # Get the order ID
        
        # Create order items
        for product_id, quantity in session['cart'].items():
            product = Product.query.get(int(product_id))
            if product:
                order_item = OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    product_name=product.name,
                    quantity=quantity,
                    price=product.price
                )
                db.session.add(order_item)
        
        # Create EcoCash payment record
        ecocash_payment = EcoCashPayment(
            order_id=order.id,
            amount=total_amount,
            ecocash_number=ecocash_number,
            status='pending'
        )
        db.session.add(ecocash_payment)
        
        db.session.commit()
        
        # Clear cart
        session.pop('cart', None)
        
        flash('Order created successfully! Please make EcoCash payment.', 'success')
        return redirect(url_for('payment_instructions', order_id=order.id))
    
    return render_template('checkout.html', 
                         cart_items=cart_items, 
                         total_amount=total_amount,
                         user=current_user)

@app.route('/payment_instructions/<int:order_id>')
@login_required
def payment_instructions(order_id):
    order = Order.query.get_or_404(order_id)
    
    # Verify order belongs to current user
    if order.user_id != current_user.id and not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    payment = EcoCashPayment.query.filter_by(order_id=order_id).first()
    
    return render_template('payment_instructions.html', 
                         order=order, 
                         payment=payment)

@app.route('/submit_payment/<int:order_id>', methods=['POST'])
@login_required
def submit_payment(order_id):
    order = Order.query.get_or_404(order_id)
    
    if order.user_id != current_user.id:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    ecocash_reference = request.form.get('ecocash_reference')
    
    payment = EcoCashPayment.query.filter_by(order_id=order_id).first()
    if payment:
        payment.ecocash_reference = ecocash_reference
        payment.status = 'submitted'
        payment.submitted_at = datetime.utcnow()
        
        order.status = 'paid'
        
        db.session.commit()
        flash('Payment details submitted! We will verify your payment and contact you for delivery.', 'success')
    else:
        flash('Payment record not found', 'error')
    
    return redirect(url_for('order_confirmation', order_id=order_id))

@app.route('/order_confirmation/<int:order_id>')
@login_required
def order_confirmation(order_id):
    order = Order.query.get_or_404(order_id)
    if order.user_id != current_user.id and not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    payment = EcoCashPayment.query.filter_by(order_id=order_id).first()
    
    return render_template('order_confirmation.html', 
                         order=order, 
                         payment=payment)

# Admin Routes
@app.route('/admin')
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    total_products = Product.query.count()
    pending_orders = Order.query.filter_by(status='pending').count()
    total_payments = EcoCashPayment.query.count()
    pending_payments = EcoCashPayment.query.filter_by(status='submitted').count()
    
    # Get recent orders (last 5)
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    
    # Get pending payments for display
    pending_payments_list = EcoCashPayment.query.filter_by(status='submitted').order_by(EcoCashPayment.created_at.desc()).limit(5).all()
    
    return render_template('admin/dashboard.html', 
                         total_products=total_products,
                         pending_orders=pending_orders,
                         total_payments=total_payments,
                         pending_payments=pending_payments,
                         recent_orders=recent_orders,
                         pending_payments_list=pending_payments_list)

@app.route('/admin/products')
@login_required
def admin_products():
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    products = Product.query.all()
    return render_template('admin/products.html', products=products)

@app.route('/admin/products/add', methods=['GET', 'POST'])
@login_required
def add_product():
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        price = float(request.form.get('price'))
        category = request.form.get('category')
        
        product = Product(
            name=name,
            description=description,
            price=price,
            category=category
        )
        
        db.session.add(product)
        db.session.commit()
        
        flash('Product added successfully!', 'success')
        return redirect(url_for('admin_products'))
    
    return render_template('admin/add_product.html')

@app.route('/admin/products/edit/<int:product_id>', methods=['GET', 'POST'])
@login_required
def edit_product(product_id):
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    product = Product.query.get_or_404(product_id)
    
    if request.method == 'POST':
        product.name = request.form.get('name')
        product.description = request.form.get('description')
        product.price = float(request.form.get('price'))
        product.category = request.form.get('category')
        product.in_stock = 'in_stock' in request.form
        
        db.session.commit()
        
        flash('Product updated successfully!', 'success')
        return redirect(url_for('admin_products'))
    
    return render_template('admin/edit_product.html', product=product)

@app.route('/admin/products/delete/<int:product_id>')
@login_required
def delete_product(product_id):
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    product = Product.query.get_or_404(product_id)
    db.session.delete(product)
    db.session.commit()
    
    flash('Product deleted successfully!', 'success')
    return redirect(url_for('admin_products'))

@app.route('/admin/orders')
@login_required
def admin_orders():
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return render_template('admin/orders.html', orders=orders)

@app.route('/admin/payments')
@login_required
def admin_payments():
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    payments = EcoCashPayment.query.order_by(EcoCashPayment.created_at.desc()).all()
    return render_template('admin/payments.html', payments=payments)

@app.route('/admin/verify_payment/<int:payment_id>')
@login_required
def verify_payment(payment_id):
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    payment = EcoCashPayment.query.get_or_404(payment_id)
    payment.status = 'verified'
    payment.verified_at = datetime.utcnow()
    payment.order.status = 'paid'
    
    db.session.commit()
    
    flash('Payment verified successfully! Order is now ready for delivery.', 'success')
    return redirect(url_for('admin_payments'))

@app.route('/admin/system_info')
@login_required
def admin_system_info():
    if not current_user.is_admin:
        flash('Access denied', 'error')
        return redirect(url_for('index'))
    
    system_name = platform.node()
    hostname = socket.gethostname()
    platform_info = platform.platform()
    python_version = platform.python_version()
    
    return render_template('admin/system_info.html',
                         system_name=system_name,
                         hostname=hostname,
                         platform_info=platform_info,
                         python_version=python_version,
                         now=datetime.utcnow())

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        
        if not User.query.filter_by(username='admin').first():
            admin = User(
                username='admin',
                email='admin@leos.com',
                password='admin123',
                phone='0771234567',
                address='University of Zimbabwe',
                is_admin=True
            )
            db.session.add(admin)
            
            sample_products = [
                Product(name='Black Label', description='Premium beer', price=2.50, category='beer'),
                Product(name='Zambezi Lager', description='Traditional lager', price=2.00, category='beer'),
                Product(name='Castle Lager', description='South African lager', price=2.25, category='beer'),
                Product(name='Hunter\'s Gold', description='Cider drink', price=3.00, category='cider'),
                Product(name='Red Label Wine', description='House wine', price=8.00, category='wine'),
                Product(name='Jameson Whisky', description='Irish whiskey', price=12.00, category='whisky'),
                Product(name='Smirnoff Vodka', description='Premium vodka', price=10.00, category='vodka'),
            ]
            
            for product in sample_products:
                db.session.add(product)
            
            db.session.commit()
            print("Database created with admin user and sample products!")
    
    app.run(debug=True)