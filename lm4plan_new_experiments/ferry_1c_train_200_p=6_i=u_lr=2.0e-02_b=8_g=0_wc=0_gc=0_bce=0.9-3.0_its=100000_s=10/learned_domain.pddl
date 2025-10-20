(define (domain learned_domain)

 (:predicates
 	(p1)
 	(p2)
 	(p3)
 	(p4)
 	(p5)
 	(p6)
 )

 (:action board(0_1)
 	:parameters ()
 	:precondition (and
 		(p2)
 		(p3)
 		(p5))
 	:effect (and
 		(p1)
 		(p2)
 		(not (p3)))
 )

 (:action board(0_2)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p4)
 		(p6))
 	:effect (and
 		(p1)
 		(p3))
 )

 (:action debark(0_1)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p2))
 	:effect (and
 		(p2)
 		(p3)
 		(p5)
 		(not (p1))
 		(not (p4))
 		(not (p6)))
 )

 (:action debark(0_2)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p3)
 		(p6))
 	:effect (and
 		(p3)
 		(p4)
 		(not (p1))
 		(not (p5)))
 )

 (:action sail(1_2)
 	:parameters ()
 	:precondition (and
 		(p2))
 	:effect (and
 		(p3)
 		(p6)
 		(not (p2)))
 )

 (:action sail(2_1)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p6))
 	:effect (and
 		(p2)
 		(not (p6)))
 )

)