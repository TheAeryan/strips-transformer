(define (domain learned_domain)

 (:predicates
 	(p1)
 	(p2)
 	(p3)
 )

 (:action a(0)
 	:parameters ()
 	:precondition (and
 		(p2)
 		(p3))
 	:effect (and
 		(p1)
 		(not (p2))
 		(not (p3)))
 )

 (:action b(0)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p3))
 	:effect (and
 		(p2)
 		(not (p1))
 		(not (p3)))
 )

 (:action c(0)
 	:parameters ()
 	:precondition (and)
 	:effect (and
 		(p3))
 )

)