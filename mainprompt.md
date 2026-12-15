This prompt file will serve as the main prompt to setup the framework for the application takeoff

Note : The application is an api manager for an E-commerce like platform but with specialize selling and buying concept related to bulk and solo buy buying deal.

The application structure is planned to go as follows :

1. The application will have the following module and each module will have all its model, schema, route, repository,services to serve the logic and other related files like dependecies
2. below are the list of expected modules
   i. account : this is where all security architecture will reside, the model,schema,session management, jwt, user login notification
   ii. business : that has details of where you apply to be a seller, review of seller application, where profile of the business owners can be view,update business /sellers details,upload document,view uploaded document, manage sellers and business members role
   iii. promo: we will setup promo here when seller signify interest to by an Ad, the Ad can be view, can be rolloer/extended, can also be cancelled and moderated if required.
   iv. offer : seller setup product upload as an offer, offers/order can be listed, edited, updated any of the listing details and can also be archived
   v. slot: slot module manages the logic of slot sharing, slot allocation when the order is been listed,statistics views of the order,payment and invite of potential buyers to take slots from the listing.
   vi. commerce: cart management, payment method, view order, request refund, open/response to a dispute, dispute resolution management
   vii. finance: this modelu will be all about payment management, ledger, invoices,fess and commision management
   viii. configuration: subscriptions fee approval, managing order category lists, setting promo period length and notification template management
   ix. admin : This is where alot of administrative management logic lives such as serach and management of user accounts,suspend or unlock of sellers or users,grant or revoke role,audit trail review and management,IP settings for admin team
3. with all the modules highlighted above also create specific database configuration, migration process for alembic migration.
4. Note also that superbase auth.user will be used as the main table for user credentials stores and will have a foreign key to a users table on the account schema that will created when running the migration process.
5. setup all the database configuration files required, we will be using supabase pooler and create placeholders for the configuration parameters that will be required for the DB connections.
6. also create the main.py file and also setup the route gateway that will be use for the api endpoint of all the modules

Ask me any further query if you need information at any point to complete the task set out in this steps